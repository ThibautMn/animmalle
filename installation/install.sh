#!/usr/bin/env bash
# Installateur AnimMalle par phases (voir installation/README.md).
# Principes, tirés des incidents des premières installations :
#  - tout contrôler avant d'agir (phase check, lancée aussi en tête de « all ») ;
#  - installer soi-même chaque prérequis manquant, détecté par paquet et non par le PATH ;
#  - une seule règle de lecture du YAML (lib/check.py), partagée par toutes les phases ;
#  - en cas d'échec, nommer la phase, la ligne et la commande ; journaliser dans installation/logs ;
#  - vérifier réellement le résultat (services actifs, API et Nuxt joignables via Nginx).
set -Eeuo pipefail
umask 077

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname -- "$SCRIPT_DIR")"
VENV="$PROJECT_DIR/.venv"
CONFIG="$SCRIPT_DIR/config_principal.yaml"
PHASE="${1:-}"
# Un compte non root n'a souvent pas /usr/sbin dans son PATH (nginx, ss…).
PATH="$PATH:/usr/local/sbin:/usr/sbin:/sbin"
export PATH

NVM_VERSION="${NVM_VERSION:-v0.40.3}"
NODE_MAJOR="${NODE_MAJOR:-24}"
NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
PG_LOCAL=0
KEEPALIVE_PID=''
TEE_PID=''
SYSTEM_PACKAGES=(python3 python3-venv ffmpeg poppler-utils libreoffice-writer fonts-liberation curl ca-certificates nginx iproute2 bubblewrap postgresql-client)

# Affiche un message d'étape préfixé par « ==> ».
# Paramètres : tous les mots du message.
# Sortie : texte sur la sortie standard.
say() { printf '==> %s\n' "$*"; }
# Affiche un avertissement non bloquant.
# Paramètres : tous les mots du message.
# Sortie : texte « Attention : … » sur la sortie d'erreur.
warn() { printf 'Attention : %s\n' "$*" >&2; }
# Arrête l'installation avec un message d'erreur nommant la phase en cours.
# Paramètres : tous les mots du message.
# Sortie : texte sur la sortie d'erreur, puis sortie avec le code 1.
fail() { printf 'ERREUR [%s] : %s\n' "${PHASE:-install}" "$*" >&2; exit 1; }
# Rapporte une commande en échec (piège ERR) : phase, commande, code et ligne de install.sh.
# Paramètres : $1 numéro de ligne, $2 commande en échec (fournis par le piège).
# Sortie : message sur la sortie d'erreur, puis sortie avec le code de la commande.
on_error() {
  local status=$? line=$1 command=$2
  printf 'ERREUR [%s] : la commande « %s » a échoué (code %s, install.sh ligne %s).\n' \
    "${PHASE:-install}" "$command" "$status" "$line" >&2
  [[ -n "${INSTALL_LOG:-}" ]] && printf 'Journal complet : %s\n' "$INSTALL_LOG" >&2
  exit "$status"
}
trap 'on_error "$LINENO" "$BASH_COMMAND"' ERR

# Affiche l'aide : liste des phases, distributions prises en charge et emplacement du journal.
# Paramètres : aucun.
# Sortie : texte sur la sortie standard.
usage() {
  cat <<'HELP'
Usage : installation/install.sh PHASE
  check         Contrôler système, YAML et prérequis sans rien modifier (sans sudo)
  dependencies  Paquets système (Python, Nginx, ffmpeg, poppler-utils, LibreOffice Writer, curl, PostgreSQL si local), venv et dépendances backend
  node          Installer nvm puis Node 24 LTS s'ils sont absents ou incompatibles (sans sudo, dans ~/.nvm)
  frontend      Installer Node si nécessaire, puis les dépendances verrouillées, tests et build Nuxt
  schema        Créer rôle et base absents, sauvegarder (pg_dump) si des migrations s'appliquent à une base existante, puis appliquer Alembic
  restore       Reprendre les données du dump sur une base vide (étape 4)
  data          Contrôler les données après mise à jour : champs riches à nettoyer, auteurs à rattacher (lecture seule ;
                ANIMMALLE_APPLY_CLEANUP=1 applique le nettoyage après sauvegarde automatique)
  test          Tests backend (base jetable) et installation, pip check, ruff ; sans toucher à la base réelle
  audit         Audit des dépendances (pip-audit, npm audit) ; nécessite l'accès réseau, avertit sans bloquer
  prepare       Générer Nginx/systemd dans installation/generated sans les appliquer
  deploy        Installer Nginx/systemd, redémarrer les services et vérifier le routage
  all           dependencies, check, node, frontend, schema, restore, data puis deploy
  --help        Afficher cette aide
Aucune phase n'est exécutée par défaut. Ne pas lancer avec sudo.
Supporté : Debian 12/13, Ubuntu 24.04. Journal : installation/logs/install-*.log
HELP
}

# --- Journal ---------------------------------------------------------------
# Nettoie à la sortie du script : arrête le renouvellement sudo et attend la fin de l'écriture du journal.
# Paramètres : aucun.
# Sortie : aucune sortie.
cleanup() {
  [[ -z "$KEEPALIVE_PID" ]] || kill "$KEEPALIVE_PID" 2>/dev/null || true
  if [[ -n "$TEE_PID" ]]; then
    exec 1>&- 2>&-
    wait "$TEE_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT
# Démarre le journal installation/logs/install-DATE-PHASE.log (une seule fois pour « all » et ses sous-phases).
# Paramètres : aucun (utilise PHASE).
# Sortie : sortie standard et d'erreur dupliquées dans le journal ; exporte INSTALL_LOG.
start_log() {
  # Une seule journalisation pour « all » et ses sous-phases.
  if [[ -n "${INSTALL_LOG:-}" ]]; then
    say "Phase $PHASE"
    return 0
  fi
  mkdir -p "$SCRIPT_DIR/logs"
  INSTALL_LOG="$SCRIPT_DIR/logs/install-$(date +%Y%m%d-%H%M%S)-$PHASE.log"
  export INSTALL_LOG
  exec > >(tee -a "$INSTALL_LOG") 2>&1
  TEE_PID=$!
  say "Phase $PHASE — $(date '+%F %T') — journal : $INSTALL_LOG"
}

# --- Système ---------------------------------------------------------------
# Vérifie que la distribution est prise en charge (Debian 12/13, Ubuntu 24.04).
# Paramètres : aucun.
# Sortie : aucune sortie ; arrête l'installation sinon.
check_os() {
  [[ -r /etc/os-release ]] || fail 'Distribution non reconnue (/etc/os-release absent).'
  # shellcheck disable=SC1091
  ( . /etc/os-release; case "${ID:-}:${VERSION_ID:-}" in debian:12|debian:13|ubuntu:24.04) ;; *) exit 1 ;; esac ) \
    || fail 'Distributions prises en charge : Debian 12/13, Ubuntu 24.04.'
}
# Vérifie que sudo existe et obtient l'authentification de l'utilisateur (le mot de passe n'est ni stocké ni journalisé).
# Paramètres : aucun.
# Sortie : aucune sortie ; arrête l'installation si l'authentification est refusée.
authenticate_sudo() {
  command -v sudo >/dev/null || fail 'sudo est requis pour les opérations système.'
  if ! sudo -n true 2>/dev/null; then
    say 'Authentification administrateur : saisir le mot de passe dans le terminal si sudo le demande.'
  fi
  sudo -v || fail 'Authentification sudo refusée.'
}
# Renouvelle l'authentification sudo en arrière-plan pour les phases longues (npm, build).
# Paramètres : aucun.
# Sortie : aucune sortie ; mémorise le processus dans KEEPALIVE_PID.
start_sudo_keepalive() {
  # Les phases longues (npm, build) dépassent le délai sudo : le renouveler en arrière-plan.
  ( while kill -0 "$$" 2>/dev/null; do sudo -n true || exit 0; sleep 50; done ) </dev/null >/dev/null 2>&1 &
  KEEPALIVE_PID=$!
}
# Indique si un paquet Debian est installé.
# Paramètres : $1 nom du paquet (python3-venv est accepté dès que le module venv fonctionne).
# Sortie : code retour 0 si installé, 1 sinon.
package_installed() {
  # python3-venv est un métapaquet : python3.X-venv suffit.
  [[ "$1" != python3-venv ]] || ! python3 -c 'import ensurepip, venv' 2>/dev/null || return 0
  [[ "$(dpkg-query -W -f='${db:Status-Abbrev}' "$1" 2>/dev/null)" == ii* ]]
}
# Indique si un serveur PostgreSQL local est installé (paquet postgresql-N). Tout serveur (Debian ou dépôt PGDG,
# quelle que soit la version) convient : ne jamais installer le métapaquet « postgresql » à côté d'un serveur existant.
# Paramètres : aucun.
# Sortie : code retour 0 si présent, 1 sinon.
postgres_server_installed() {
  dpkg-query -W -f='${Package} ${db:Status-Abbrev}\n' 'postgresql-[0-9]*' 2>/dev/null | grep -Eq '^postgresql-[0-9]+ ii'
}
# Indique si un cluster PostgreSQL local en ligne écoute sur un port donné.
# Paramètres : $1 numéro de port.
# Sortie : code retour 0 si un cluster est en ligne, 1 sinon.
postgres_cluster_online() {
  command -v pg_lsclusters >/dev/null || return 1
  pg_lsclusters -h 2>/dev/null | awk -v port="$1" '$3 == port && $4 ~ /^online/ { found = 1 } END { exit !found }'
}
# Installe PostgreSQL local s'il est absent, l'active au démarrage et vérifie que le cluster écoute sur PG_PORT.
# Paramètres : aucun (utilise PG_PORT).
# Sortie : aucune sortie ; arrête l'installation si aucun cluster n'est en ligne.
ensure_postgres() {
  if postgres_server_installed; then
    say 'Serveur PostgreSQL local déjà installé : conservé tel quel.'
  else
    ensure_packages postgresql
  fi
  sudo systemctl enable --now postgresql
  postgres_cluster_online "$PG_PORT" \
    || fail "aucun cluster PostgreSQL en ligne sur le port $PG_PORT (voir « pg_lsclusters ») : aligner postgresql.port du YAML ou démarrer le cluster."
}
# Installe, avec apt, ceux des paquets demandés qui manquent.
# Paramètres : noms de paquets.
# Sortie : messages d'avancement ; ne fait rien si tout est présent.
ensure_packages() {
  local missing=() package
  for package in "$@"; do package_installed "$package" || missing+=("$package"); done
  if (( ${#missing[@]} == 0 )); then
    say "Paquets système présents : $*"
    return 0
  fi
  say "Installation des paquets manquants : ${missing[*]}"
  sudo apt-get update
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "${missing[@]}"
}

# --- Configuration ---------------------------------------------------------
# Vérifie que config_principal.yaml existe, appartient au compte courant et a les permissions 600 ou 400.
# Paramètres : aucun.
# Sortie : aucune sortie ; arrête l'installation sinon.
check_config_file() {
  [[ -f "$CONFIG" ]] || fail 'installation/config_principal.yaml absent : le créer depuis config_principal.example.yaml puis « chmod 600 ».'
  [[ -O "$CONFIG" ]] || fail 'installation/config_principal.yaml doit appartenir au compte courant.'
  local mode
  mode="$(stat -c %a "$CONFIG")"
  [[ "$mode" == 600 || "$mode" == 400 ]] || fail "installation/config_principal.yaml a les permissions $mode : lancer « chmod 600 $CONFIG »."
}
# Vérifie que l'environnement Python du projet existe et fournit yaml et sqlalchemy.
# Paramètres : aucun.
# Sortie : aucune sortie ; arrête l'installation sinon.
require_venv() {
  [[ -x "$VENV/bin/python" ]] && "$VENV/bin/python" -c 'import yaml, sqlalchemy' 2>/dev/null \
    || fail 'Environnement Python absent ou incomplet : lancer la phase dependencies.'
}
# Valide le YAML avec lib/check.py et récupère ses faits.
# Paramètres : $1 « database » (connexion) ou « full » (tout, y compris le rendu Nginx/systemd).
# Sortie : exporte PG_LOCAL (1 si PostgreSQL est local) et PG_PORT ; code retour 1 si le YAML est invalide.
check_config() {
  local output key value
  output="$("$VENV/bin/python" "$SCRIPT_DIR/lib/check.py" "$1")" || return 1
  while IFS='=' read -r key value; do
    case "$key" in PG_LOCAL|PG_PORT) printf -v "$key" '%s' "$value"; export "${key?}" ;; esac
  done <<<"$output"
}
# Variante de check_config qui arrête l'installation si le YAML est invalide.
# Paramètres : $1 « database » ou « full ».
# Sortie : comme check_config.
require_config() {
  check_config "$1" || fail 'corriger installation/config_principal.yaml (message ci-dessus).'
}

# --- Contrôles issus des chantiers de sécurité et de refactorisation --------
# Vérifie (backend/files/sandbox.py) que le bac à sable bwrap des convertisseurs est installé et utilisable.
# Paramètres : aucun.
# Sortie : message ou avertissement ; code retour 1 si bwrap est absent.
check_sandbox() {
  if ! command -v bwrap >/dev/null; then
    warn 'bubblewrap absent (phase dependencies) : les conversions ffmpeg/LibreOffice/pdftoppm tourneraient sans isolation.'
    return 1
  fi
  if bwrap --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
       --proc /proc --dev /dev --unshare-all true >/dev/null 2>&1; then
    say 'Bac à sable bwrap utilisable.'
  else
    warn 'bwrap est installé mais inutilisable (espaces de noms utilisateur refusés). Debian : « sudo sysctl -w kernel.unprivileged_userns_clone=1 » ; Ubuntu >= 23.10 : autoriser bwrap dans AppArmor ou « sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0 ». Avec backend.sandbox: bwrap, les conversions échoueraient.'
  fi
}
# Affiche les recommandations de configuration de lib/check.py (informatives).
# Paramètres : aucun.
# Sortie : un avertissement par recommandation.
report_advice() {
  local note
  while IFS= read -r note; do
    [[ -z "$note" ]] || warn "config_principal.yaml : $note"
  done < <("$VENV/bin/python" "$SCRIPT_DIR/lib/check.py" advice 2>/dev/null || true)
}
# Lit l'état Alembic de la base avec lib/verify.py.
# Paramètres : aucun.
# Sortie : renseigne MIGRATION_STATE, MIGRATION_CURRENT, MIGRATION_HEAD, DB_HOST, DB_PORT, DB_USER, DB_NAME ; code retour 1 si la lecture échoue.
load_migration_facts() {
  local output key value
  MIGRATION_STATE=''; MIGRATION_CURRENT=''; MIGRATION_HEAD=''; DB_HOST=''; DB_PORT=''; DB_USER=''; DB_NAME=''
  output="$("$VENV/bin/python" "$SCRIPT_DIR/lib/verify.py" migrations)" || return 1
  while IFS='=' read -r key value; do
    case "$key" in
      MIGRATION_STATE|MIGRATION_CURRENT|MIGRATION_HEAD|DB_HOST|DB_PORT|DB_USER|DB_NAME) printf -v "$key" '%s' "$value" ;;
    esac
  done <<<"$output"
}
# Explique l'état des migrations de la base (à jour, en retard, non gérée, vide ou injoignable).
# Paramètres : aucun.
# Sortie : message ou avertissement.
report_migrations() {
  load_migration_facts || { warn 'état des migrations illisible.'; return 0; }
  case "$MIGRATION_STATE" in
    ok) say "Schéma à jour (révision $MIGRATION_HEAD)." ;;
    behind)
      warn "migrations en attente (base : $MIGRATION_CURRENT ; code : $MIGRATION_HEAD). Les lancer avec « install.sh schema » (sauvegarde pg_dump automatique), puis « install.sh deploy » : les sessions ouvertes avant la mise à jour seront refusées une fois."
      ;;
    unmanaged) warn 'la base contient des tables non gérées par Alembic : intervention manuelle nécessaire.' ;;
    empty) say 'Base vide : sera structurée par la phase schema.' ;;
    unreachable) say 'Base injoignable : normal avant la phase schema.' ;;
  esac
}
# Sauvegarde la base avec pg_dump dans installation/sauvegardes.
# Paramètres : $1 étiquette placée dans le nom du fichier.
# Sortie : chemin affiché ; arrête l'installation si la sauvegarde échoue.
make_backup() {
  local target="$SCRIPT_DIR/sauvegardes/$1-$(date +%Y%m%d-%H%M%S).dump"
  say "Sauvegarde pg_dump : $target"
  "$VENV/bin/python" "$SCRIPT_DIR/lib/verify.py" backup "$target" \
    || fail "sauvegarde impossible. La faire à la main (pg_dump -Fc -h $DB_HOST -p $DB_PORT -U $DB_USER $DB_NAME > fichier.dump), puis relancer avec ANIMMALLE_SKIP_BACKUP=1."
}
# Sauvegarde la base si des migrations vont s'appliquer à une base existante (sauf ANIMMALLE_SKIP_BACKUP=1).
# Paramètres : aucun.
# Sortie : messages ; ne fait rien si la base est à jour.
backup_before_migration() {
  load_migration_facts || { warn 'état des migrations illisible : sauvegarde non vérifiée.'; return 0; }
  [[ "$MIGRATION_STATE" == behind ]] || return 0
  say "Migrations en attente ($MIGRATION_CURRENT -> $MIGRATION_HEAD) sur une base existante."
  if [[ "${ANIMMALLE_SKIP_BACKUP:-0}" == 1 ]]; then
    warn 'sauvegarde ignorée (ANIMMALLE_SKIP_BACKUP=1).'
    return 0
  fi
  make_backup avant-migration
}
# Avertit (ils gardent l'ancien code et l'ancien schéma en mémoire) si des services AnimMalle actifs doivent être redémarrés pour prendre en compte le nouveau code ou schéma.
# Paramètres : aucun.
# Sortie : avertissement éventuel.
warn_restart_services() {
  local service active=()
  for service in animmalle-backend animmalle-frontend; do
    ! systemctl is-active --quiet "$service" 2>/dev/null || active+=("$service")
  done
  (( ${#active[@]} == 0 )) || warn "services actifs (${active[*]}) : lancer « install.sh deploy » pour les redémarrer avec le nouveau code et le nouveau schéma."
}

# --- Node ------------------------------------------------------------------
# Indique si le Node et npm du PATH sont compatibles avec Nuxt (22.22.3+, 24.15+ ou 26+).
# Paramètres : aucun.
# Sortie : code retour 0 si compatibles, 1 sinon.
node_compatible() {
  command -v node >/dev/null && command -v npm >/dev/null && node -e 'const [a,b,c] = process.versions.node.split(".").map(Number); process.exit((a === 22 && (b > 22 || b === 22 && c >= 3)) || (a === 24 && b >= 15) || a >= 26 ? 0 : 1)'
}
# Charge nvm dans le shell et sélectionne sa version par défaut de Node.
# Paramètres : aucun.
# Sortie : code retour 1 si nvm est absent ou son chargement échoue.
load_nvm() {
  [[ -s "$NVM_DIR/nvm.sh" ]] || return 1
  export NVM_DIR
  local status
  set +eu; trap - ERR
  # shellcheck disable=SC1091
  . "$NVM_DIR/nvm.sh"
  status=$?
  # Un Node système incompatible peut masquer celui de nvm : sélectionner la version par défaut de nvm.
  nvm use default >/dev/null 2>&1
  set -eu; trap 'on_error "$LINENO" "$BASH_COMMAND"' ERR
  return $status
}
# Trouve un Node compatible (PATH puis nvm) sans rien installer.
# Paramètres : aucun.
# Sortie : exporte ANIMMALLE_NODE (chemin de node) ; code retour 1 si aucun Node compatible.
resolve_node() {
  node_compatible || { load_nvm || true; }
  node_compatible || return 1
  ANIMMALLE_NODE="$(command -v node)"
  export ANIMMALLE_NODE
}
# Garantit un Node compatible : installe nvm puis Node NODE_MAJOR s'ils manquent (sans sudo, dans NVM_DIR).
# Paramètres : aucun.
# Sortie : exporte ANIMMALLE_NODE ; arrête l'installation en cas d'échec.
ensure_node() {
  resolve_node && return 0
  if ! [[ -s "$NVM_DIR/nvm.sh" ]]; then
    command -v curl >/dev/null || fail 'curl est requis pour installer nvm (lancer la phase dependencies).'
    say "Installation de nvm $NVM_VERSION dans $NVM_DIR"
    local installer
    installer="$(mktemp)"
    curl -fsSL "https://raw.githubusercontent.com/nvm-sh/nvm/$NVM_VERSION/install.sh" -o "$installer" \
      || fail 'Téléchargement de nvm impossible (accès à raw.githubusercontent.com requis, proxy HTTP éventuel via https_proxy).'
    PROFILE=/dev/null bash "$installer"
    rm -f "$installer"
  fi
  load_nvm || fail 'nvm installé mais introuvable.'
  say "Installation de Node $NODE_MAJOR (LTS) via nvm"
  local status
  set +eu; trap - ERR
  nvm install "$NODE_MAJOR" && nvm alias default "$NODE_MAJOR" >/dev/null && nvm use "$NODE_MAJOR" >/dev/null
  status=$?
  set -eu; trap 'on_error "$LINENO" "$BASH_COMMAND"' ERR
  (( status == 0 )) || fail 'Échec de l’installation de Node via nvm.'
  resolve_node || fail "Node $NODE_MAJOR installé mais incompatible avec Nuxt (>= 24.15 requis)."
}

# --- Contrôles en lecture seule -------------------------------------------
# Indique si un port TCP local est déjà en écoute.
# Paramètres : $1 numéro de port.
# Sortie : code retour 0 si utilisé, 1 sinon.
port_in_use() {
  command -v ss >/dev/null && [[ -n "$(ss -ltnH "sport = :$1" 2>/dev/null)" ]]
}
# Phase check : contrôle système, YAML, PostgreSQL, Node, bac à sable et ports, sans rien modifier ni sudo.
# Paramètres : aucun.
# Sortie : rapport complet ; arrête l'installation si une erreur bloquante est détectée.
phase_check() {
  # Rapporte tous les points d'un coup. Erreurs (YAML) : code 1. Avertissements : corrigés par dependencies/node.
  local errors=0 warnings=0 package
  check_os
  say 'Système pris en charge.'
  for package in "${SYSTEM_PACKAGES[@]}"; do
    package_installed "$package" || { warn "paquet $package absent (phase dependencies)."; warnings=1; }
  done
  check_config_file
  require_venv
  if check_config database; then
    if [[ "$PG_LOCAL" == 1 ]]; then
      if ! postgres_server_installed; then
        warn 'serveur PostgreSQL local absent (phase dependencies).'; warnings=1
      elif ! postgres_cluster_online "$PG_PORT"; then
        warn "aucun cluster PostgreSQL en ligne sur le port $PG_PORT (pg_lsclusters)."; errors=1
      else
        say "PostgreSQL local en ligne sur le port $PG_PORT."
        report_migrations
      fi
    else
      say 'PostgreSQL distant : il doit accepter la connexion du YAML ; la base est créée si le rôle a CREATEDB.'
      report_migrations
    fi
  else
    errors=1
  fi
  if (( errors == 0 )) && check_config full; then
    say 'YAML valide (base, backend, OIDC/LDAP, Nginx, Gunicorn, Nuxt).'
  else
    warn 'le déploiement (phases prepare/deploy/all) sera refusé tant que ce point n’est pas corrigé.'
    errors=1
  fi
  if resolve_node; then
    say "Node compatible : $ANIMMALLE_NODE ($(node --version))."
  else
    warn 'Node compatible absent (phase node).'; warnings=1
  fi
  check_sandbox || warnings=1
  report_advice
  # Ports internes déjà pris par un autre programme que nos services.
  local ports port service
  ports="$("$VENV/bin/python" - "$CONFIG" <<'PY' 2>/dev/null || true
import sys, yaml
c = yaml.safe_load(open(sys.argv[1], encoding='utf-8'))
print(str(c['gunicorn']['bind']).rsplit(':', 1)[-1], 'animmalle-backend')
print(c['nuxt']['port'], 'animmalle-frontend')
PY
)"
  while read -r port service; do
    [[ -n "$port" ]] || continue
    if port_in_use "$port" && ! systemctl is-active --quiet "$service" 2>/dev/null; then
      warn "le port $port est déjà utilisé par un autre programme que $service."; errors=1
    fi
  done <<<"$ports"
  if (( errors )); then
    fail 'contrôle en échec : corriger les erreurs ci-dessus puis relancer « install.sh check ».'
  elif (( warnings )); then
    say 'Contrôle terminé : YAML valide ; prérequis manquants installés par les phases dependencies et node.'
  else
    say 'Contrôle terminé : aucun problème détecté.'
  fi
}

# --- Phases ----------------------------------------------------------------
# Phase dependencies : installe paquets système, environnement Python, dépendances backend et PostgreSQL local si besoin.
# Paramètres : aucun.
# Sortie : messages d'avancement.
phase_dependencies() {
  check_os
  authenticate_sudo
  ensure_packages "${SYSTEM_PACKAGES[@]}"
  python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' || fail 'Python >= 3.11 requis.'
  if ! { [[ -x "$VENV/bin/python" ]] && "$VENV/bin/python" -c '' 2>/dev/null; }; then
    say "Création de l'environnement Python $VENV"
    python3 -m venv --clear "$VENV"
  fi
  "$VENV/bin/python" -m pip install --disable-pip-version-check -q -r "$PROJECT_DIR/backend/requirements.txt"
  "$VENV/bin/python" -m pip check
  if [[ -f "$CONFIG" ]]; then
    check_config_file
    require_config database
    [[ "$PG_LOCAL" != 1 ]] || ensure_postgres
  else
    warn 'config_principal.yaml absent : PostgreSQL local non installé (relancer dependencies après sa création).'
  fi
  say 'Dépendances système et backend prêtes.'
}
# Phase node : installe Node via nvm si nécessaire.
# Paramètres : aucun.
# Sortie : versions de Node et npm.
phase_node() {
  ensure_node
  say "Node $(node --version) et npm $(npm --version) disponibles : $ANIMMALLE_NODE"
}
# Phase frontend : installe les dépendances verrouillées, lance les tests puis construit Nuxt.
# Paramètres : aucun.
# Sortie : sorties de npm ; arrête l'installation si le build est absent.
phase_frontend() {
  ensure_node
  [[ -f "$PROJECT_DIR/frontend/package-lock.json" ]] || fail 'frontend/package-lock.json absent.'
  cd "$PROJECT_DIR/frontend"
  # npm ci respecte le verrou ; --ignore-scripts évite l'exécution des scripts postinstall de paquets tiers.
  npm ci --ignore-scripts --no-audit --no-fund
  npm run test
  npm run build
  npm run test:postbuild
  [[ -f .output/server/index.mjs ]] || fail 'Build Nuxt terminé sans .output/server/index.mjs.'
  say 'Frontend construit.'
}
# Phase schema : crée rôle et base absents, sauvegarde si besoin, applique les migrations Alembic.
# Paramètres : aucun.
# Sortie : messages d'avancement.
phase_schema() {
  require_venv
  check_config_file
  require_config database
  # sudo n'est nécessaire que pour administrer un PostgreSQL local.
  [[ "$PG_LOCAL" != 1 ]] || authenticate_sudo
  # Base existante en retard sur les migrations : la sauvegarder avant de la modifier.
  backup_before_migration
  "$VENV/bin/python" "$SCRIPT_DIR/lib/database.py" schema
  warn_restart_services
  say 'Suite : « install.sh data » vérifie les données historiques (nettoyage des champs riches, rattachement des auteurs).'
}
# Phase restore : reprend le dump historique sur une base vide (sans écraser de données).
# Paramètres : aucun.
# Sortie : tables restaurées ou message d'absence de restauration.
phase_restore() {
  require_venv
  check_config_file
  require_config database
  "$VENV/bin/python" "$SCRIPT_DIR/lib/database.py" restore
}
# Phase data : contrôle les champs riches à nettoyer et les auteurs à rattacher ; applique le nettoyage si ANIMMALLE_APPLY_CLEANUP=1.
# Paramètres : aucun.
# Sortie : compte rendu et avertissements.
phase_data() {
  require_venv
  check_config_file
  require_config database
  load_migration_facts || fail 'état des migrations illisible (base injoignable ?).'
  case "$MIGRATION_STATE" in
    ok) ;;
    behind) warn 'migrations en attente : lancer « install.sh schema » avant de contrôler les données.'; return 0 ;;
    *) warn 'base absente, vide ou non gérée par Alembic : contrôle des données ignoré.'; return 0 ;;
  esac
  local args=() output key value
  local CLEANUP_APPLIED='' CLEANUP_PENDING=0 AUTEURS_PENDING=0 AUTEURS_SANS_COMPTE=0 AUTEURS_AMBIGUS=0 DATA=''
  if [[ "${ANIMMALLE_APPLY_CLEANUP:-0}" == 1 ]]; then
    [[ "${ANIMMALLE_SKIP_BACKUP:-0}" == 1 ]] || make_backup avant-nettoyage
    args+=(--apply-cleanup)
  fi
  output="$("$VENV/bin/python" "$SCRIPT_DIR/lib/verify.py" data "${args[@]}")" || fail 'contrôle des données impossible (message ci-dessus).'
  while IFS='=' read -r key value; do
    case "$key" in
      DATA|CLEANUP_APPLIED|CLEANUP_PENDING|AUTEURS_PENDING|AUTEURS_SANS_COMPTE|AUTEURS_AMBIGUS) printf -v "$key" '%s' "$value" ;;
    esac
  done <<<"$output"
  [[ "$DATA" != skipped ]] || { warn 'contrôle des données ignoré (schéma non à jour).'; return 0; }
  [[ -z "$CLEANUP_APPLIED" ]] || say "Nettoyage appliqué : $CLEANUP_APPLIED ligne(s) de champs riches assainie(s)."
  if (( CLEANUP_PENDING > 0 )); then
    warn "$CLEANUP_PENDING ligne(s) de champs riches contiennent encore du HTML non nettoyé (contenus historiques : risque de XSS stocké). Après sauvegarde : « ANIMMALLE_APPLY_CLEANUP=1 ./installation/install.sh data » (équivalent de PYTHONPATH=backend .venv/bin/python -m animmalle.cleanup --apply)."
  else
    say 'Champs riches : rien à nettoyer.'
  fi
  if (( AUTEURS_PENDING > 0 )); then
    warn "$AUTEURS_PENDING ligne(s) historiques (animations, commentaires) peuvent être rattachées au compte de leur auteur. Après sauvegarde : PYTHONPATH=backend .venv/bin/python -m animmalle.auteurs (simulation) puis --apply."
  else
    say 'Auteurs : aucune ligne rattachable à un compte pour le moment.'
  fi
  (( AUTEURS_SANS_COMPTE == 0 )) || say "$AUTEURS_SANS_COMPTE nom(s) d'auteur sans compte : normal tant que les agents ne se sont pas connectés ; relancer « install.sh data » ensuite (les droits reposent sur le nom en attendant)."
  (( AUTEURS_AMBIGUS == 0 )) || warn "$AUTEURS_AMBIGUS nom(s) d'auteur portés par plusieurs comptes : lignes non rattachées ; voir PYTHONPATH=backend .venv/bin/python -m animmalle.auteurs."
}
# Phase test : tests backend (base jetable) et d'installation, pip check et ruff ; jamais la base réelle.
# Paramètres : aucun.
# Sortie : résultats des tests ; arrête l'installation si l'un échoue.
phase_test() {
  require_venv
  local failed=0
  cd "$PROJECT_DIR"
  say 'Tests backend (base jetable, jamais la base réelle)'
  env -u ANIMMALLE_TEST_POSTGRES PYTHONPATH=backend "$VENV/bin/python" -W error::ResourceWarning -m unittest discover -s backend/tests || failed=1
  say 'Tests d’installation'
  "$VENV/bin/python" -m unittest discover -s installation/tests || failed=1
  "$VENV/bin/python" -m pip check || failed=1
  if [[ -x "$VENV/bin/ruff" ]]; then
    "$VENV/bin/ruff" check backend || failed=1
  else
    warn 'ruff absent (outil de développement) : .venv/bin/pip install -r backend/requirements-dev.txt pour l’analyse statique.'
  fi
  say 'Tests frontend : lancés par « install.sh frontend » (npm test, build, test:postbuild). Non lancé ici : « npm run test:browser » (Playwright, navigateurs et services requis).'
  (( failed == 0 )) || fail 'tests en échec (voir ci-dessus).'
  say 'Tests réussis.'
}
# Phase audit : audit des dépendances Python et npm (réseau requis).
# Paramètres : aucun.
# Sortie : résultats ; simple avertissement en cas de vulnérabilité.
phase_audit() {
  local findings=0
  cd "$PROJECT_DIR"
  if [[ -x "$VENV/bin/pip-audit" ]]; then
    "$VENV/bin/pip-audit" -r backend/requirements.txt || findings=1
  else
    warn 'pip-audit absent (outil de développement) : .venv/bin/pip install -r backend/requirements-dev.txt puis relancer.'
  fi
  if resolve_node; then
    (cd frontend && npm audit --omit=dev --audit-level=high && npm audit --audit-level=high) || findings=1
  else
    warn 'Node compatible absent : audit npm ignoré (phase node).'
  fi
  if (( findings )); then
    warn 'audit : vulnérabilité signalée ou audit impossible (réseau) ; voir backend/README.md et frontend/README.md avant de mettre à jour.'
  else
    say 'Audit des dépendances sans vulnérabilité haute.'
  fi
}
# Phase prepare : génère les configurations Nginx et systemd dans installation/generated, sans les appliquer.
# Paramètres : aucun.
# Sortie : message de confirmation.
phase_prepare() {
  require_venv
  check_config_file
  resolve_node || fail 'Node compatible introuvable : lancer la phase node.'
  "$VENV/bin/python" "$SCRIPT_DIR/lib/deploy.py" prepare
}
# Phase deploy : installe Nginx et systemd, redémarre les services et vérifie le routage.
# Paramètres : aucun.
# Sortie : étapes et vérifications.
phase_deploy() {
  require_venv
  check_config_file
  resolve_node || fail 'Node compatible introuvable : lancer la phase node.'
  [[ -f "$PROJECT_DIR/frontend/.output/server/index.mjs" ]] || fail 'Frontend non construit : lancer la phase frontend.'
  require_config full
  authenticate_sudo
  ensure_packages nginx curl
  "$VENV/bin/python" "$SCRIPT_DIR/lib/deploy.py" apply
}
# Phase all : enchaîne dependencies, check, node, frontend, schema, restore, data et deploy (relance sans risque).
# Paramètres : aucun.
# Sortie : messages d'avancement ; arrête l'installation à la première phase en échec.
phase_all() {
  check_os
  check_config_file
  authenticate_sudo
  start_sudo_keepalive
  local phase
  for phase in dependencies check node frontend schema restore data deploy; do
    "$SCRIPT_DIR/install.sh" "$phase" || fail "phase $phase en échec : corriger puis relancer « install.sh $phase » et les suivantes, ou « install.sh all » (relance sans risque)."
  done
  say 'Installation complète terminée. À lancer à part : « install.sh test » et « install.sh audit » (réseau), puis « install.sh data » après les premières connexions.'
}

# --- Point d'entrée ---------------------------------------------------------
[[ $# -eq 1 ]] || { usage; exit 2; }
case "$PHASE" in
  --help|-h) usage; exit 0 ;;
  check|dependencies|node|frontend|prepare|schema|restore|data|test|audit|deploy|all) ;;
  *) usage; exit 2 ;;
esac
[[ $EUID -ne 0 ]] || fail 'Lancer sous le compte applicatif, sans sudo.'
start_log
"phase_$PHASE"
