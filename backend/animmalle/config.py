"""Lecture de la connexion depuis l'unique configuration YAML centrale."""

import logging
import re
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from sqlalchemy.engine import URL

CONFIG_PATH = Path(__file__).resolve().parents[2] / 'installation' / 'config_principal.yaml'


logger = logging.getLogger(__name__)

SECRET_MIN_LENGTH = 8
PLACEHOLDER_PREFIXES = ('REMPLACER', 'CHANGEME', 'CHANGE_ME', 'CHANGE-ME', 'EXAMPLE', 'EXEMPLE', 'PASSWORD')

ROOT = CONFIG_PATH.parents[1]
DEFAULT_BANNERS = 'backend/bannières'


# --- Lecture et petits validateurs réutilisables -----------------------------------------


def _read_yaml(path):
    """Lit le YAML central ; message unique si le fichier est absent ou illisible.

    Paramètres :
        path : chemin du fichier YAML.

    Retourne :
        le contenu décodé (chargement sûr).

    Lève :
        ValueError si le fichier est absent ou n'est pas un YAML valide.
    """
    try:
        with Path(path).open(encoding='utf-8') as stream:
            return yaml.safe_load(stream)
    except (OSError, yaml.YAMLError):
        raise ValueError('Configuration YAML centrale absente ou illisible.') from None


def _http_url(value, *, origin_only=False, allow_query=True):
    """Indique si une valeur est une adresse HTTP(S) sans identifiants ni fragment.

    Paramètres :
        value : valeur à tester.
        origin_only : refuse aussi tout chemin autre que « / » (et toute requête).
        allow_query : accepte ou non une requête (?…) quand `origin_only` est faux.

    Retourne :
        True si l'adresse est acceptable, sinon False.
    """
    parsed = urlsplit(value) if isinstance(value, str) else None
    if not parsed or parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.username or parsed.fragment:
        return False
    if origin_only:
        return not parsed.query and parsed.path in ('', '/')
    return allow_query or not parsed.query


def _https_or_dev(url, allow_http):
    """Vérifie qu'une adresse est en https, ou en http vers la machine locale si le mode développement l'autorise.

    Paramètres :
        url : adresse à tester.
        allow_http : autorise http vers localhost, 127.0.0.1 ou ::1.

    Retourne :
        True si l'adresse est acceptable.
    """
    parts = urlsplit(url)
    return parts.scheme == 'https' or (allow_http and parts.hostname in ('localhost', '127.0.0.1', '::1'))


def _is_bool(value):
    """Teste qu'une valeur est un vrai booléen (et non un entier).

    Paramètres :
        value : valeur à tester.

    Retourne :
        True si la valeur est de type bool.
    """
    return type(value) is bool


def _is_int(value, low, high=None):
    """Teste qu'une valeur est un entier strict (les booléens sont refusés) dans l'intervalle [low, high].

    Paramètres :
        value : valeur à tester.
        low : borne minimale incluse.
        high : borne maximale incluse (None = pas de maximum).

    Retourne :
        True si la valeur convient.
    """
    return type(value) is int and value >= low and (high is None or value <= high)


def _is_port(value):
    """Teste qu'une valeur est un numéro de port valide.

    Paramètres :
        value : valeur à tester.

    Retourne :
        True si c'est un entier entre 1 et 65535.
    """
    return _is_int(value, 1, 65535)


def _is_str_list(value):
    """Teste qu'une valeur est une liste de chaînes.

    Paramètres :
        value : valeur à tester.

    Retourne :
        True si c'est une liste dont tous les éléments sont des chaînes.
    """
    return isinstance(value, list) and all(isinstance(x, str) for x in value)


def _single_line(value):
    """Teste qu'une valeur est une chaîne sans saut de ligne (protège les en-têtes et la configuration).

    Paramètres :
        value : valeur à tester.

    Retourne :
        True si c'est une chaîne d'une seule ligne.
    """
    return isinstance(value, str) and '\n' not in value and '\r' not in value


def _check_secret(value, name):
    """Refuse un secret trop court ou resté à une valeur d'exemple (« REMPLACER… », « changeme »…).

    Paramètres :
        value : secret à contrôler.
        name : nom du champ, utilisé dans le message d'erreur.

    Retourne :
        rien.

    Lève :
        ValueError si le secret est invalide.
    """
    if (
        not isinstance(value, str)
        or len(value) < SECRET_MIN_LENGTH
        or value.strip().upper().replace(' ', '').startswith(PLACEHOLDER_PREFIXES)
    ):
        raise ValueError(f'{name} : secret de {SECRET_MIN_LENGTH} caractères minimum, sans valeur d’exemple, requis.')


def _section(data, name):
    """Extrait une section de la configuration.

    Paramètres :
        data : configuration complète.
        name : nom de la section.

    Retourne :
        le dictionnaire de la section (vide si elle est absente).

    Lève :
        ValueError si la section n'est pas un dictionnaire.
    """
    value = data.get(name, {})
    if not isinstance(value, dict):
        raise ValueError(f'Configuration {name} invalide.')
    return value


# --- Connexion à la base ------------------------------------------------------------------


def load_database_url(path=CONFIG_PATH):
    """Construit l'URL de connexion PostgreSQL à partir de la section `postgresql` du YAML.

    Paramètres :
        path : chemin du YAML central.

    Retourne :
        un objet `URL` SQLAlchemy (pilote psycopg) ; le mot de passe n'apparaît pas dans sa représentation texte.

    Lève :
        ValueError si la section, un champ, le port ou le mot de passe est invalide.
    """
    data = _read_yaml(path)
    pg = data.get('postgresql') if isinstance(data, dict) else None
    if not isinstance(pg, dict):
        raise ValueError('Section postgresql requise.')
    for key in ('host', 'database', 'username', 'password'):
        if not isinstance(pg.get(key), str) or not pg[key].strip():
            raise ValueError(f'Champ postgresql.{key} requis et non vide.')
    if not _is_port(pg.get('port')):
        raise ValueError('Port PostgreSQL invalide.')
    _check_secret(pg['password'], 'postgresql.password')
    return URL.create(
        'postgresql+psycopg',
        username=pg['username'],
        password=pg['password'],
        host=pg['host'],
        port=pg['port'],
        database=pg['database'],
    )


# --- Validation par section ---------------------------------------------------------------


def _validate_backend(backend):
    """Valide la clé secrète de l'application.

    Paramètres :
        backend : section `backend` de la configuration.

    Retourne :
        rien.

    Lève :
        ValueError si `secret_key` est trop courte ou reste à la valeur d'exemple.
    """
    secret = backend.get('secret_key')
    if not isinstance(secret, str) or len(secret) < 32 or secret.startswith('REMPLACER'):
        raise ValueError('backend.secret_key : secret aléatoire de 32 caractères minimum requis.')


def _validate_public(public):
    """Valide les adresses publiques du frontend et de l'API (origines HTTP(S) sans chemin).

    Paramètres :
        public : section `public` de la configuration.

    Retourne :
        rien.

    Lève :
        ValueError si une adresse est invalide.
    """
    for key in ('frontend_url', 'api_url'):
        if not _http_url(public.get(key), origin_only=True):
            raise ValueError(f'public.{key} doit être une origine HTTP(S).')


def _validate_cookies_and_limits(backend):
    """Valide les réglages de cookie de session, la durée de session et la taille maximale des envois.

    Paramètres :
        backend : section `backend` de la configuration.

    Retourne :
        rien.

    Lève :
        ValueError si une valeur est invalide ou si SameSite=None est utilisé sans cookie sécurisé.
    """
    if not _is_bool(backend.get('cookie_secure')):
        raise ValueError('backend.cookie_secure doit être un booléen.')
    if backend.get('cookie_samesite') not in ('Lax', 'Strict', 'None'):
        raise ValueError('backend.cookie_samesite invalide.')
    if backend['cookie_samesite'] == 'None' and not backend['cookie_secure']:
        raise ValueError('SameSite=None requiert cookie_secure=true.')
    for key in ('session_hours', 'max_upload_mb'):
        if not _is_int(backend.get(key), 1, 1024):
            raise ValueError(f'backend.{key} invalide.')


def _validate_proxy(proxy):
    """Valide le nombre de relais de confiance par en-tête transféré.

    Paramètres :
        proxy : section `proxy` de la configuration.

    Retourne :
        rien.

    Lève :
        ValueError si un compteur n'est pas un entier de 0 à 10.
    """
    for key in ('x_for', 'x_proto', 'x_host', 'x_port', 'x_prefix'):
        if not _is_int(proxy.get(key), 0, 10):
            raise ValueError(f'proxy.{key} invalide.')


def _validate_local_auth(auth):
    """Valide les comptes de l'authentification locale (identifiant, nom, mot de passe haché, groupes).

    Paramètres :
        auth : section `auth` de la configuration.

    Retourne :
        rien.

    Lève :
        ValueError si un compte est invalide ou si les identités ne sont pas uniques.
    """
    users = auth.get('users')
    if not isinstance(users, list) or not users:
        raise ValueError('auth.users requis en mode local (mots de passe hachés).')
    for user in users:
        if (
            not isinstance(user, dict)
            or not all(isinstance(user.get(k), str) and user[k] for k in ('login', 'name', 'password_hash'))
            or len(user['name']) > 100
            or not _is_str_list(user.get('groups'))
        ):
            raise ValueError('Compte local invalide.')
    if len({u['login'] for u in users}) != len(users) or len({u['name'] for u in users}) != len(users):
        raise ValueError('Les identités locales doivent être uniques.')


def _validate_ldap_auth(auth):
    """Valide la configuration LDAP : champs, attributs, port, chiffrement et mot de passe de service.

    Paramètres :
        auth : section `auth` de la configuration (complétée avec les valeurs par défaut).

    Retourne :
        rien.

    Lève :
        ValueError si la configuration est invalide ou transmettrait des mots de passe en clair sans dérogation.
    """
    ldap = auth.get('ldap', {})
    if not isinstance(ldap, dict):
        raise ValueError('Configuration LDAP invalide.')
    for key in ('host', 'base_dn', 'user_dn', 'login_attribute', 'name_attribute', 'group_attribute'):
        if not isinstance(ldap.get(key), str) or not ldap[key]:
            raise ValueError(f'auth.ldap.{key} requis.')
    names = [ldap[k] for k in ('login_attribute', 'name_attribute', 'group_attribute')] + [
        ldap.get('mail_attribute') or 'mail'
    ]
    if not all(isinstance(name, str) and re.fullmatch(r'[A-Za-z][A-Za-z0-9-]*', name) for name in names):
        raise ValueError('Attribut LDAP invalide.')
    if (
        '{login}' not in ldap['user_dn']
        or not _is_port(ldap.get('port'))
        or not _is_bool(ldap.get('ssl'))
        or not _is_int(ldap.get('timeout'), 1, 60)
    ):
        raise ValueError('Configuration LDAP invalide.')
    if not _is_bool(ldap.get('start_tls', True)):
        raise ValueError('auth.ldap.start_tls doit être un booléen.')
    if not _is_bool(ldap.setdefault('allow_plaintext', False)):
        raise ValueError('auth.ldap.allow_plaintext doit être un booléen.')
    if not ldap['ssl'] and not ldap.get('start_tls', True):
        if not ldap['allow_plaintext']:
            raise ValueError(
                'auth.ldap : ssl et start_tls désactivés transmettraient les mots de passe en clair ; '
                'activer l’un des deux (allow_plaintext: true réservé au développement).'
            )
        logger.warning('LDAP sans chiffrement (auth.ldap.allow_plaintext) : mots de passe transmis en clair.')
    if ldap.get('service_password') not in (None, ''):
        _check_secret(ldap['service_password'], 'auth.ldap.service_password')


def _validate_auth(auth):
    """Valide la section d'authentification selon son mode (`local` ou `ldap`).

    Paramètres :
        auth : section `auth` de la configuration.

    Retourne :
        rien.

    Lève :
        ValueError si le mode ou les groupes sont invalides.
    """
    if auth.get('mode') not in ('ldap', 'local') or not _is_str_list(auth.get('admin_groups')):
        raise ValueError('Configuration auth invalide.')
    if 'thesaurus_groups' in auth and not _is_str_list(auth['thesaurus_groups']):
        raise ValueError('auth.thesaurus_groups invalide.')
    if auth['mode'] == 'local':
        _validate_local_auth(auth)
    else:
        _validate_ldap_auth(auth)


def validate_oidc(auth, public):
    """Complète et valide `auth.oidc` (facultatif) ; désactivé si `discovery_url` ou `client_id` est vide.

    Paramètres :
        auth : section `auth` ; reçoit en retour la configuration OpenID complétée dans `auth['oidc']`.
        public : section `public`, qui fournit l'adresse de redirection par défaut.

    Retourne :
        rien (la section `auth` est modifiée en place).

    Lève :
        ValueError si un champ est invalide, non sécurisé ou incompatible avec le mode LDAP.
    """
    oidc = auth.get('oidc') or {}
    if not isinstance(oidc, dict):
        raise ValueError('auth.oidc invalide.')
    only = oidc.get('only_oidc_connexion', False)
    if not _is_bool(only):
        raise ValueError('auth.oidc.only_oidc_connexion doit être un booléen.')
    cfg = {
        'provider_name': oidc.get('provider_name') or 'OpenID',
        'discovery_url': oidc.get('discovery_url') or '',
        'client_id': oidc.get('client_id') or '',
        'client_secret': oidc.get('client_secret') or '',
        'scope': oidc.get('scope') or 'openid profile email',
        'redirect_uri': oidc.get('redirect_uri') or public['frontend_url'].rstrip('/') + '/oidc',
        'only_oidc_connexion': only,
        'login_claim': oidc.get('login_claim') or 'preferred_username',
        'allow_http': oidc.get('allow_http', False),
        'endpoint_origins': oidc.get('endpoint_origins') or [],
        'issuer': oidc.get('issuer') or '',
    }
    if not _is_bool(cfg['allow_http']):
        raise ValueError('auth.oidc.allow_http doit être un booléen.')
    origins = cfg['endpoint_origins']
    if not isinstance(origins, list) or not all(_http_url(item, origin_only=True) for item in origins):
        raise ValueError('auth.oidc.endpoint_origins doit être une liste d’origines HTTP(S).')
    text_keys = (
        'provider_name',
        'discovery_url',
        'client_id',
        'client_secret',
        'scope',
        'redirect_uri',
        'login_claim',
        'issuer',
    )
    for key in text_keys:
        if not _single_line(cfg[key]):
            raise ValueError(f'auth.oidc.{key} invalide.')
    if cfg['discovery_url'] and cfg['client_id']:
        if not _http_url(cfg['discovery_url']):
            raise ValueError('auth.oidc.discovery_url doit être une adresse HTTP(S).')
        if not _https_or_dev(cfg['discovery_url'], cfg['allow_http']):
            raise ValueError('auth.oidc.discovery_url doit être en https (http://localhost avec allow_http: true).')
        if cfg['issuer'] and not _https_or_dev(cfg['issuer'], cfg['allow_http']):
            raise ValueError('auth.oidc.issuer doit être une adresse https (http://localhost avec allow_http: true).')
        insecure = [url for url in origins if not _https_or_dev(url, cfg['allow_http'])]
        if insecure:
            raise ValueError('auth.oidc.endpoint_origins doit être en https.')
        if not cfg['client_secret']:
            raise ValueError('auth.oidc.client_secret requis.')
        _check_secret(cfg['client_secret'], 'auth.oidc.client_secret')
        if auth['mode'] == 'ldap' and not (
            auth.get('ldap', {}).get('service_bind_dn') and auth['ldap'].get('service_password')
        ):
            raise ValueError(
                'OpenID avec LDAP requiert auth.ldap.service_bind_dn et service_password (recherche du compte).'
            )
    auth['oidc'] = cfg


def _resolve_paths(data):
    """Rend absolus les chemins du YAML (relatifs à la racine du dépôt) et refuse le dossier historique.

    Paramètres :
        data : configuration complète, modifiée en place (chemins `paths.*` et certificat LDAP).

    Retourne :
        rien.

    Lève :
        ValueError si un chemin est manquant, invalide, introuvable ou situé dans le dossier historique.
    """
    auth, paths = data['auth'], data['paths']
    if auth['mode'] == 'ldap':
        ca_file = auth['ldap'].get('ca_certs_file')
        if ca_file not in (None, ''):
            if not isinstance(ca_file, str) or not ca_file.strip():
                raise ValueError('auth.ldap.ca_certs_file doit être un chemin de certificat PEM.')
            ca_path = (ROOT / ca_file).resolve()
            if not ca_path.is_file():
                raise ValueError('auth.ldap.ca_certs_file : fichier introuvable.')
            auth['ldap']['ca_certs_file'] = str(ca_path)
    for key in ('uploads', 'pages', 'pictograms'):
        value = paths.get(key)
        if not isinstance(value, str) or not value:
            raise ValueError(f'paths.{key} requis.')
        paths[key] = (ROOT / value).resolve()
    if paths.get('thumbnails') not in (None, ''):
        if not isinstance(paths['thumbnails'], str):
            raise ValueError('paths.thumbnails doit être un chemin.')
        paths['thumbnails'] = (ROOT / paths['thumbnails']).resolve()
    banners = paths.get('banners')
    if banners is not None and (not isinstance(banners, str) or not banners.strip()):
        raise ValueError('paths.banners doit être un chemin.')
    paths['banners'] = (ROOT / (banners or DEFAULT_BANNERS)).resolve()
    historical_root = ROOT / 'ancien_animalle'
    for key in ('uploads', 'pages', 'thumbnails', 'banners'):
        if paths.get(key) and paths[key].is_relative_to(historical_root):
            raise ValueError('Les répertoires modifiables doivent être hors du dossier historique.')


def _validate_extensions(backend):
    """Valide la liste des extensions de fichiers autorisées.

    Paramètres :
        backend : section `backend` de la configuration.

    Retourne :
        rien.

    Lève :
        ValueError si la liste est vide ou contient autre chose que des extensions alphanumériques.
    """
    extensions = backend.get('allowed_extensions')
    if (
        not isinstance(extensions, list)
        or not extensions
        or not all(isinstance(x, str) and x.isalnum() for x in extensions)
    ):
        raise ValueError('backend.allowed_extensions invalide.')


def _validate_gunicorn(gunicorn):
    """Valide l'adresse d'écoute, le nombre de processus et le délai de Gunicorn.

    Paramètres :
        gunicorn : section `gunicorn` de la configuration.

    Retourne :
        rien.

    Lève :
        ValueError si une valeur est invalide.
    """
    if (
        not isinstance(gunicorn.get('bind'), str)
        or not gunicorn['bind']
        or not all(_is_int(gunicorn.get(k), 1) for k in ('workers', 'timeout'))
    ):
        raise ValueError('Configuration gunicorn invalide.')


def _validate_limits(backend, gunicorn):
    """Valide les limites des traitements lourds (conversions, transcodages, export, caches), avec valeurs par défaut.

    Paramètres :
        backend : section `backend`, complétée en place avec les valeurs par défaut.
        gunicorn : section `gunicorn`, dont le délai borne `conversion_timeout`.

    Retourne :
        rien.

    Lève :
        ValueError si une limite est hors bornes ou incohérente.
    """
    ranges = {
        'max_conversions': (2, 1, 16),
        'max_transcodes': (2, 1, 16),
        'max_export_mb': (512, 1, 65536),
        'cache_max_mb': (2048, 1, 1048576),
        # Limitation de débit : échecs de connexion par login et par IP sur la fenêtre, requêtes coûteuses par minute.
        'login_attempts_per_login': (5, 1, 1000),
        'login_attempts_per_ip': (20, 1, 100000),
        'login_window_minutes': (15, 1, 1440),
        'heavy_requests_per_minute': (30, 1, 100000),
        # Sessions : durée absolue depuis la connexion et période de revalidation des groupes auprès de l'annuaire.
        'session_absolute_hours': (168, 1, 8760),
        'groups_revalidate_minutes': (15, 1, 1440),
    }
    for key, (default, low, high) in ranges.items():
        if not _is_int(backend.setdefault(key, default), low, high):
            raise ValueError(f'backend.{key} invalide.')
    if backend['session_absolute_hours'] < backend['session_hours']:
        raise ValueError('backend.session_absolute_hours doit être au moins égal à backend.session_hours.')
    if backend.setdefault('sandbox', 'auto') not in ('auto', 'bwrap', 'none'):
        raise ValueError('backend.sandbox doit valoir auto, bwrap ou none.')
    if not _is_int(backend.setdefault('sandbox_memory_mb', 4096), 256, 1048576):
        raise ValueError('backend.sandbox_memory_mb invalide.')
    # Chaque outil doit finir avant que Gunicorn ne remplace le processus.
    timeout = backend.setdefault('conversion_timeout', max(1, min(45, gunicorn['timeout'] - 5)))
    if not _is_int(timeout, 1) or timeout >= gunicorn['timeout']:
        raise ValueError('backend.conversion_timeout doit être un entier inférieur à gunicorn.timeout.')


def _validate_taxhub(data):
    """Valide la section `taxhub`, facultative : adresse absente ou vide = fonction désactivée (`api_url` vaut alors
    '').

    Paramètres :
        data : configuration complète ; la section `taxhub` est normalisée en place.

    Retourne :
        rien.

    Lève :
        ValueError si l'adresse, les hôtes de médias ou l'option réseau privé sont invalides.
    """
    taxhub = data['taxhub'] = _section(data, 'taxhub')
    url = taxhub.get('api_url')
    if url is None or url == '':
        taxhub['api_url'] = ''
    elif _http_url(url, allow_query=False):
        taxhub['api_url'] = url.rstrip('/')
    else:
        raise ValueError('taxhub.api_url doit être une adresse HTTP(S).')
    hosts = taxhub.setdefault('media_hosts', [])
    pattern = re.compile(r'[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?')
    if not isinstance(hosts, list) or not all(isinstance(h, str) and pattern.fullmatch(h) for h in hosts):
        raise ValueError('taxhub.media_hosts doit être une liste de noms d’hôtes.')
    taxhub['media_hosts'] = [host.lower() for host in hosts]
    agent = taxhub.setdefault('user_agent', 'animmalle')
    if not isinstance(agent, str) or not agent.strip() or len(agent) > 200 or not agent.isprintable():
        raise ValueError('taxhub.user_agent doit être un texte court sans caractère de contrôle.')
    taxhub['user_agent'] = agent.strip()
    if not _is_bool(taxhub.setdefault('allow_private_network', False)):
        raise ValueError('taxhub.allow_private_network doit être un booléen.')


def _validate_mail(data):
    """Valide la section `mail` (SMTP) ; rien n'est contrôlé tant que l'envoi est désactivé.

    Paramètres :
        data : configuration complète.

    Retourne :
        rien.

    Lève :
        ValueError si la configuration SMTP ou les destinataires sont invalides.
    """
    mail = data.get('mail', {})
    if not isinstance(mail, dict) or not _is_bool(mail.get('enabled', False)):
        raise ValueError('Configuration mail invalide.')
    if not mail.get('enabled'):
        return
    if (
        not all(_single_line(mail.get(k)) and mail[k] for k in ('host', 'sender'))
        or not _is_port(mail.get('port'))
        or not _is_bool(mail.get('starttls'))
    ):
        raise ValueError('Configuration SMTP invalide.')
    if not _is_bool(mail.get('use_ssl', False)):
        raise ValueError('mail.use_ssl doit être un booléen.')
    if mail.get('use_ssl') and mail['starttls']:
        raise ValueError('mail.use_ssl et mail.starttls ne peuvent pas être activés ensemble.')
    # Destinataires des notifications de pages ; les mails de compte vont à l'utilisateur concerné.
    recipients = mail.get('recipients') or []
    if not isinstance(recipients, list) or not all(_single_line(x) and '@' in x for x in recipients):
        raise ValueError('mail.recipients invalide.')


def load_settings(path=CONFIG_PATH):
    """Charge et valide les paramètres applicatifs ; aucune valeur secrète par défaut.

    Paramètres :
        path : chemin du YAML central.

    Retourne :
        le dictionnaire de configuration validé, avec chemins résolus et valeurs par défaut ajoutées.

    Lève :
        ValueError si le fichier ou l'une de ses sections est invalide.
    """
    data = _read_yaml(path)
    if not isinstance(data, dict):
        raise ValueError('Configuration YAML invalide.')
    for section in ('backend', 'auth', 'paths', 'public', 'gunicorn', 'proxy'):
        if not isinstance(data.get(section), dict):
            raise ValueError(f'Section {section} requise ; consulter le fichier exemple.')
    _validate_backend(data['backend'])
    _validate_public(data['public'])
    _validate_cookies_and_limits(data['backend'])
    _validate_proxy(data['proxy'])
    _validate_auth(data['auth'])
    validate_oidc(data['auth'], data['public'])
    _resolve_paths(data)
    _validate_extensions(data['backend'])
    _validate_gunicorn(data['gunicorn'])
    _validate_limits(data['backend'], data['gunicorn'])
    _validate_taxhub(data)
    _validate_mail(data)
    return data
