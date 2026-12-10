# Installation — étapes 2 à 6

État courant : backend et frontend implémentés. Voir la section « Déploiement —
étape 6 » en fin de document. Les sections précédentes conservent le journal
des opérations réellement effectuées aux étapes antérieures.

`install.sh` est créé mais **n'a pas été exécuté**. Les phases sont explicites,
sans action par défaut. Les chemins sont résolus depuis le script, quel que soit
le répertoire courant. Ne pas lancer le script lui-même avec `sudo`.

Commandes préparées pour les prochaines étapes, à lancer uniquement après leur
autorisation :

```sh
./installation/install.sh dependencies
./installation/install.sh schema
./installation/install.sh restore
```

La phase `dependencies` prend en charge Debian 12/13 et Ubuntu 24.04 avec apt.
Elle utilise `sudo` pour installer Python et son module venv ; sudo gère lui-même
le mot de passe. Le venv `.venv/` appartient au compte applicatif. Pip réconcilie
les versions avec `backend/requirements.txt`, puis contrôle leur compatibilité.
Aucune nouvelle bibliothèque n'est introduite à cette étape. Les versions sont
celles documentées à l'étape 1 ; aucune installation n'a été vérifiée ici.

Avant `schema`, PostgreSQL et son client `psql` doivent être installés.
La phase appelle `sudo -v` : sudo demande le mot de passe dans le terminal.
Pour une connexion locale (`localhost`, `127.0.0.1` ou `::1`) sur 5432,
elle démarre le service via `sudo systemctl start postgresql`, puis utilise
`sudo -u postgres psql` avec le socket `/var/run/postgresql` et le port 5432.
Le compte système postgres et son accès administratif local doivent fonctionner.
Le rôle du YAML (`animmalle` par défaut) est créé avec LOGIN et le mot de passe
configuré seulement s'il manque. La base absente est créée avec ce rôle comme
propriétaire ; aucun privilège superutilisateur ou CREATEDB ne lui est accordé.
Les rôles et bases existants sont conservés, sans changement de mot de passe,
de propriétaire ou de droits. Un mot de passe existant différent du YAML fera
donc échouer la connexion et nécessitera une correction explicite.
Le secret SQL transite par l'entrée standard de psql ; sa sortie est capturée
et n'est jamais affichée en cas d'erreur. Ne pas activer la journalisation SQL
complète pendant le provisionnement. Le mot de passe sudo reste géré par sudo.

Pour un serveur distant ou un autre port, le rôle doit être préprovisionné avec
LOGIN, les droits de propriétaire et, si la base manque, CREATEDB. La base de
maintenance postgres doit alors être accessible avec ces identifiants. Aucun
provisionnement via sudo local n'est tenté sur ce serveur.
Les migrations s'exécutent sous le compte applicatif avec les identifiants YAML.

Copier manuellement `config_principal.example.yaml` en `config_principal.yaml`,
renseigner la connexion et protéger le fichier : propriétaire égal au compte
applicatif, permissions 600 (ou 400). Le script ne remplace pas la configuration.
La configuration réelle reste ignorée par Git et ne doit jamais être publiée.

La phase `schema` crée seulement la base absente, refuse les bases système,
refuse des tables publiques préexistantes sans `alembic_version`, puis exécute
`alembic upgrade head`. Les identifiants sont lus directement du YAML par le
chargeur backend. Aucun secret n'est placé dans les arguments de commande.
Les messages des pilotes et la sortie des migrations sont masqués en cas
d'échec pour éviter leur divulgation. Le script ne supprime aucune base et ne
restaure aucune donnée. La création de base et les migrations sont deux opérations
séparées : en cas d'échec des migrations, la base créée peut subsister ; corriger
la cause avant de relancer. Éviter les exécutions concurrentes.

La phase `restore` laisse la base intacte si le dump est absent. Elle convertit
les données du format MariaDB étudié, sans exécuter le SQL source. Voir la
validation de l'étape 4 ci-dessous ; aucun `pg_restore` n'est utilisé.

À l’étape 2, `deploy` et `all` s’arrêtaient avant toute modification. Leur implémentation attendait alors
les étapes 5/6 : manifestes et verrouillage frontend, point d'entrée Gunicorn,
mode Nuxt, clés YAML de production et topologie de proxy. Le déploiement devra
installer les dépendances frontend compatibles, générer Nginx pour les adresses
frontend/API distinctes, limiter la confiance dans les en-têtes transmis,
sauvegarder la configuration existante et valider Nginx avant rechargement.
Aucune configuration Nginx provisoire n'est installée par ce script.

## Vérifications réellement effectuées

- `bash -n installation/install.sh` : syntaxe valide, sans exécution du script.
- Analyse AST de `installation/lib/database.py` : syntaxe valide, sans import ni
  connexion à PostgreSQL.
- Les quatre tests backend hors ligne passent dans le venv temporaire de l'étape 1.
- `git diff --check` : aucune erreur d'espacement.

Aucun sudo, installation, serveur, création de base ou import n'a été exécuté.
Les distributions annoncées, les droits réels, les migrations PostgreSQL et les
relances sur une base existante restent à vérifier à l'étape 3. Le script n'est
pas encore un installateur complet de production.

## Tentative de l'étape 3 — 5 novembre 2026

L'étape 3 est autorisée. Le venv du projet a été créé et les dépendances backend
installées ; `pip check` et les quatre tests backend hors ligne réussissent.
La phase `schema` a été lancée mais s'arrête avant connexion : le YAML réel est
absent. PostgreSQL 17/main est installé mais arrêté ; sudo exige une saisie
interactive indisponible pour l'agent. Aucune base, donnée ou configuration
système n'a été modifiée. Fournir le YAML protégé et un serveur PostgreSQL
joignable avant de reprendre cette phase. La validation PostgreSQL réelle et
la vérification des relances restent à faire ; aucun dump n'a été restauré.

## Authentification sudo interactive

Depuis un terminal, lancer sans préfixe sudo :

```sh
./installation/install.sh schema
```

Saisir le mot de passe lorsque sudo le demande. Si l'authentification échoue,
le script s'arrête avant les opérations sur la base. Un ticket sudo encore
valide peut éviter une nouvelle demande de mot de passe. Le YAML protégé et
le serveur PostgreSQL restent nécessaires ; le rôle local absent est créé automatiquement.

Validation de cette modification : syntaxe Bash valide, trois tests de parcours
avec sudo/Python simulés et quatre tests backend hors ligne réussis. Commande
des nouveaux tests : `.venv/bin/python -m unittest discover -s installation/tests -v`.
Aucun vrai sudo, démarrage de service ou accès à la base dans ces tests.

Validation du provisionnement local : deux tests supplémentaires vérifient les
commandes envoyées, la protection du secret et le traitement des erreurs avec
sudo/psql simulés. Les cinq tests installation et quatre tests backend passent.
Aucun provisionnement réel n'a été exécuté lors de cette modification.

## Validation réelle du schéma — après exécution utilisateur

Vérification PostgreSQL en transaction de lecture seule : connexion réussie,
révision `0001_initial`, neuf tables métier attendues présentes et vides,
aucune table supplémentaire hors version Alembic. La comparaison Alembic avec
les modèles, types et valeurs par défaut activés, ne relève aucune différence.
L'étape 3 est validée pour la création du schéma ; la relance réelle de
l'installateur n'a pas été testée par l'agent. Aucun dump n'a été restauré.


## Étape 4 — reprise effectuée le 5 novembre 2026

`./installation/install.sh restore` importe maintenant le dump MariaDB étudié
via `lib/restore.py`, sans dépendance supplémentaire ni exécution de ses ordres
CREATE/DROP/USE/SET. Le parseur accepte les INSERT VALUES de cet export, leurs
échappements MariaDB et les apostrophes doublées ; ce n'est pas un convertisseur
SQL universel. Un format différent doit être étudié avant utilisation.

Avant connexion : contrôle des neuf tables, colonnes, types, dates, longueurs,
NULL, identifiants, unicités et références. Sur PostgreSQL : verrouillage exclusif
des tables métier (attente limitée à dix secondes), contrôle que la base est à la
dernière révision des migrations (lue dans `backend/migrations`, plus une valeur
fixe), de l'inventaire et des différences Alembic avec les modèles.
Si une table contient des données, aucun import n'est effectué. Exécuter cette
phase hors utilisation applicative : les verrous bloquent aussi les lectures.

L'import conserve toutes les valeurs et compare chaque ligne relue avec la
source avant validation. Les huit séquences utilisent ALTER SEQUENCE RESTART,
transactionnel, au maximum de l'id suivant et de l'AUTO_INCREMENT exporté
(notamment 94 pour le thésaurus). Les contraintes restent actives. Toute erreur
annule données et recalage des séquences ; aucune table n'est supprimée.

Vérifications réellement exécutées :

- Neuf tests installation, dont quatre tests de conversion : échappements,
  Unicode, chaînes vides/NULL, commentaires, entrées incorrectes, doublons et
  références orphelines. Quatre tests backend réussis.
- Test PostgreSQL réel : import complet dans une transaction, comparaison de
  toutes les lignes, vérification des huit prochains identifiants, refus d'un
  second import, puis rollback. Les neuf tables sont redevenues vides et les
  séquences ont retrouvé leur état initial.
- Import définitif avec `./installation/install.sh restore` : 3 894 lignes
  enregistrées et vérifiées dans les neuf tables. Relance réelle réussie :
  « Base déjà alimentée : aucune restauration effectuée. »
- Syntaxe Bash et `git diff --check` valides. Les accès réels PostgreSQL ont été
  exécutés hors sandbox, après échec de connexion en sandbox.

Répartition : 105 animations, 19 commentaires, 452 matériels pédagogiques,
560 séquences, 85 entrées du thésaurus et 2 673 associations.
Le dump, le YAML réel et les données restent hors Git. Aucun sudo, changement
Nginx, API ou frontend n'a été nécessaire à cette étape. Les médias référencés
ne sont pas des fichiers contenus dans le dump et ne sont pas copiés ici.
Les étapes 5 et 6 attendent une nouvelle demande explicite.

## Étape 5 : backend API

L’API Flask, Marshmallow et le point d’entrée Gunicorn sont implémentés ; voir
[backend/README.md](../backend/README.md) pour les contrats, la configuration et
les validations. Python 3.11 minimum est désormais requis par les versions stables
retenues. La phase `dependencies` installe également les dépendances API.

Les comptes extérieurs exigent la section `mail` activée et le compte de lecture
LDAP (voir `backend/README.md`, « Comptes et droits »).

Le YAML exemple est enrichi (backend, public, auth, proxy, gunicorn, paths et mail).
Compléter les sections du YAML réel existant avant exploitation, en préservant
ses identifiants PostgreSQL ; aucun secret réel n’a été modifié par l’étape 5.
Les médias et pages, importés ou nouveaux, utilisent les mêmes dossiers. Les
ressources ont été déplacées dans `backend/uploads`, `backend/pages` et
`backend/pictograms`, conformément aux chemins YAML réel et exemple. Ces dossiers
locaux sont exclus de Git et doivent être inclus dans les sauvegardes, ainsi que le dossier des bannières
(`paths.banners`, défaut `backend/bannières`, ignoré par Git). Son jeu initial est versionné dans
`installation/bannieres_initiales/` et copié par `prepare`/`deploy` seulement si le dossier est vide ou absent.
`taxhub.api_url` est facultatif : vide ou absent, l’import TaxHub est désactivé (503).

À la fin de l’étape 5, `deploy` et `all` restaient bloqués jusqu’aux choix
frontend de l’étape 6. Aucun serveur, sudo, changement Nginx, restauration ou migration des
tables métier n’a été lancé à l’étape 5. Les tests PostgreSQL créent uniquement des
schémas temporaires annulés, avec contrôle des données publiques avant/après.


## Déploiement — étape 6

Le frontend est une application Nuxt CSR avec serveur Node Nitro. Il lit le YAML
central au démarrage et n’expose que l’adresse publique API. Voir
[le frontend](../frontend/README.md) pour les versions et les vérifications.
L’installateur comporte maintenant les phases suivantes, sans phase par défaut :

| Phase | Opération |
| --- | --- |
| `check` | Contrôle en lecture seule, sans sudo : système, paquets, YAML complet (base, backend, rendu Nginx/systemd), serveur et cluster PostgreSQL local, Node, ports internes, bac à sable `bwrap` réellement utilisable, recommandations du YAML (clés absentes de l’exemple, `backend.sandbox`, `proxy.x_for`, `cookie_secure`, `nginx.csp_mode`), migrations Alembic en attente |
| `dependencies` | Paquets système manquants (Python, Nginx, ffmpeg, poppler-utils, libreoffice-writer, fonts-liberation, curl, iproute2, bubblewrap, postgresql-client), venv, dépendances backend, PostgreSQL local si `postgresql.host` est local (apt/sudo) |
| `node` | Installe nvm (`NVM_VERSION`, défaut v0.40.3) dans `~/.nvm` puis Node 24 LTS (`NODE_MAJOR`) s’ils sont absents ou incompatibles ; sans sudo |
| `frontend` | Appelle la logique de la phase `node` si besoin, puis `npm ci`, tests unitaires et build Nuxt |
| `schema` | Provisionnement non destructeur et Alembic (sudo seulement si PostgreSQL est local) ; si des migrations s’appliquent à une base existante, sauvegarde `pg_dump` préalable dans `installation/sauvegardes/` (600, hors Git ; `ANIMMALLE_SKIP_BACKUP=1` pour l’ignorer après sauvegarde manuelle), puis rappel de redémarrer les services actifs |
| `restore` | Import contrôlé seulement sur base vide |
| `data` | Contrôle en lecture seule des données après mise à jour : champs riches à nettoyer (`animmalle.cleanup`) et lignes historiques à rattacher à un compte (`animmalle.auteurs`). `ANIMMALLE_APPLY_CLEANUP=1` applique le nettoyage après sauvegarde automatique ; le rattachement des auteurs reste manuel, après les premières connexions |
| `test` | Tests backend (base jetable) et installation, `pip check`, `ruff` ; ne touche jamais à la base réelle |
| `audit` | `pip-audit` (si installé via `requirements-dev.txt`) et `npm audit` ; réseau requis, avertit sans bloquer |
| `prepare` | Rendu Nginx/systemd dans `installation/generated`, sans sudo |
| `deploy` | Applique les fichiers préparés, redémarre les services puis vérifie services, API et Nuxt directement et via Nginx, puis les en-têtes de sécurité servis et les empreintes CSP des scripts en ligne de Nuxt (erreur en `enforce`, avertissement en `report-only`) |
| `all` | Enchaîne dependencies, check, node, frontend, schema, restore, data, deploy (`test` et `audit` se lancent à part) |

### Robustesse de l’installateur

Révision faite d’après les incidents des premières installations (Node absent,
PostgreSQL absent, mot de passe du rôle désaligné, base SQL_ASCII, Nginx absent ou
hors du PATH, proxy distant, nom DNS unique, messages d’erreur opaques) :

- **Contrôler avant d’agir** : `install.sh check` rapporte tous les problèmes d’un
  coup (erreurs de YAML ou ports pris : code 1 ; prérequis installables : avertissement).
  `all` vérifie le YAML et ses permissions avant tout, puis lance `check` juste après
  `dependencies`, avant Node, le build, la base et le déploiement.
- **Une seule lecture du YAML** : `lib/check.py` (validation backend + rendu Nginx/systemd)
  est utilisé par toutes les phases. Un PostgreSQL est « local » si `postgresql.host` vaut
  `localhost`, `127.0.0.1` ou `::1`, **quel que soit le port** (même règle pour
  `dependencies` et `schema`).
- **Prérequis détectés par paquet** (`dpkg-query`), pas par le PATH ; `/usr/sbin` est
  ajouté au PATH. Seuls les paquets manquants sont installés. Un serveur PostgreSQL déjà
  présent (Debian ou PGDG, toute version) est conservé : le métapaquet `postgresql`
  n’est installé que s’il n’y en a aucun, et un cluster en ligne doit écouter sur
  `postgresql.port` (`pg_lsclusters`).
- **Node** : le Node retenu (PATH s’il est compatible, sinon la version par défaut de nvm)
  est transmis explicitement au rendu systemd (`ANIMMALLE_NODE`) ; un Node système
  incompatible n’est plus incorporé dans l’unité.
- **Erreurs explicites** : chaque échec indique la phase, la commande et la ligne ;
  `deploy.py` nomme l’étape système en échec et affiche la sortie de `nginx -t`.
  Les messages des pilotes externes restent masqués (secrets).
- **Journal** : chaque lancement écrit `installation/logs/install-DATE-PHASE.log`
  (permissions 600, exclu de Git) ; `all` et ses sous-phases partagent un seul journal.
- **sudo** : demandé une fois ; `all` le renouvelle en arrière-plan pendant les phases
  longues (npm, build).
- **Vérification réelle après deploy** : services actifs, `/api/health` sur Gunicorn,
  Nuxt sur son port, puis les deux noms publics via Nginx (`curl --resolve` vers
  127.0.0.1). Avec `upstream_allow`, la boucle locale est autorisée pour ce contrôle.
  `reload-or-restart` démarre Nginx s’il était arrêté. Un site Debian `default`
  actif sur `0.0.0.0` est signalé.
- **Relances** : toutes les phases sont relançables ; en cas d’échec de `all`, relancer
  la phase indiquée puis les suivantes, ou `all`.

Les phases frontend/prepare/deploy/all **n’ont pas été exécutées via le script**
à cette étape. npm install, tests et build ont été exécutés directement ; la
préparation du déploiement est testée avec des configurations synthétiques.
Aucun sudo, rechargement Nginx, démarrage de service applicatif permanent,
migration ou restauration exécuté à l’étape 6.

Compléter le YAML réel existant depuis l’exemple, en conservant les identifiants
PostgreSQL. `nuxt.port` définit le port Node local ; `gunicorn.bind` doit être
`127.0.0.1:PORT`, différent du port Node. Node doit être dans le PATH au moment de
la préparation : le chemin absolu est incorporé dans l’unité systemd. Le compte
applicatif courant devient le compte de service ; il doit lire le YAML protégé,
écrire dans les dossiers backend configurés et traverser le chemin du dépôt.
Les chemins de déploiement doivent être sans espace ni caractères spéciaux.

Nginx, systemd et PostgreSQL sont des prérequis système. Node est installé via nvm
sous le compte applicatif si absent ou incompatible (le script nvm officiel est téléchargé
sur GitHub, version épinglée). Le chemin absolu de Node sous `~/.nvm` est incorporé dans
l’unité systemd. L’installateur ne crée aucun certificat. Seule la phase
`dependencies` installe les paquets système via apt (deploy complète seulement Nginx et curl s’ils manquent). Les noms DNS publics doivent
pointer vers l’infrastructure de déploiement. Le frontend et l’API peuvent avoir
deux noms distincts, ou le même nom : `frontend_url` et `api_url` identiques
produisent un seul bloc Nginx, `/api/` vers Gunicorn et le reste vers Nuxt. Le générateur prend en charge des
origines sans port explicite, sous le même schéma HTTP ou HTTPS.

Deux topologies :

- Relais TLS amont local : `nginx.upstream_tls: true`, Nginx écoute exclusivement
  sur `127.0.0.1:8080` et le relais de la même machine route les deux noms publics
  vers Nginx en conservant Host. Nginx impose le schéma des origines du YAML.
- Relais TLS amont distant (autre machine) : `upstream_tls: true`, `listen: 0.0.0.0:80`
  et `nginx.upstream_allow` obligatoire (liste d’adresses ou réseaux CIDR du proxy).
  Nginx génère `allow …; deny all;` pour chaque nom public : toute autre source est
  refusée. Le proxy doit préserver Host. Le trafic entre le proxy et Nginx reste en
  HTTP clair : le limiter à un réseau de confiance et filtrer aussi le port 80 par
  pare-feu. Supprimer le site Debian `default` (`/etc/nginx/sites-enabled/default`).
- TLS terminé par Nginx : `upstream_tls: false`, `listen: 0.0.0.0:443`, chemins
  `certificate` et `certificate_key` existants et lisibles par Nginx. Les deux
  domaines doivent être couverts par le certificat. Pour un environnement HTTP
  isolé, utiliser des origines HTTP et un port Nginx adapté.

Le frontend est proxifié vers Nuxt, exclusivement `/api/` vers Gunicorn sur le
nom API ; les autres chemins du nom API répondent 404. Aucun dossier du dépôt,
upload, YAML ou dump n’est servi directement par Nginx. Les en-têtes Host,
X-Forwarded-Host/Proto/Port/For sont écrasés par Nginx. Configurer la section
backend `proxy` à **un** relais de confiance pour ces en-têtes seulement si
Gunicorn est effectivement isolé sur la boucle locale. X-Forwarded-For contient
l’adresse vue par Nginx : avec un relais amont, l’IP d’origine n’est pas conservée.

Le cache d’un an des fichiers `/_nuxt/` ne s’applique qu’aux réponses réussies
(`map $status` dans la configuration générée) ; les erreurs partent en `no-store`.
Après chaque phase `frontend`, lancer `deploy` : un service resté sur l’ancien build
répond 404 sur ses fichiers et la page reste blanche.

`prepare` valide les paramètres, puis produit des fichiers sans secrets.
`deploy` sauvegarde le fichier Nginx existant en `.previous`, installe le nouveau,
exécute `nginx -t` et restaure le précédent si cette validation échoue. Les unités
systemd précédentes sont aussi sauvegardées. La validation globale Nginx peut
échouer à cause d’un autre site : consulter les journaux et corriger avant relance.
Les sorties des commandes système sont masquées en cas d’erreur pour éviter une
exposition accidentelle ; les journaux restent consultables depuis le terminal.

Après validation, deploy installe/active `animmalle-backend.service` et
`animmalle-frontend.service`, les redémarre, puis recharge Nginx. Il ne restaure
pas automatiquement les services si un démarrage échoue après cette validation :
consulter `journalctl -u animmalle-backend -u animmalle-frontend` et les sauvegardes.
La configuration réelle reste à compléter et le déploiement complet n’a pas été
validé sur la machine.

Validation de la révision de l’installateur : 25 tests installation passent
(`.venv/bin/python -m unittest discover -s installation/tests -v`), dont 8 parcours
de `install.sh` avec sudo/Python simulés (YAML contrôlé avant sudo, YAML absent ou
non protégé, PostgreSQL distant sans sudo, journal créé) et le rendu Nginx/systemd.
`install.sh check` et `install.sh prepare` ont été lancés sur la machine de
développement (lecture seule) : ils signalent correctement les origines publiques avec
port du YAML de développement, Nginx absent et les ports 8000/3000 occupés par les
serveurs de développement, et détectent le cluster PostgreSQL 17 PGDG existant.
Les phases dependencies, schema, deploy et all n’ont pas été relancées.
