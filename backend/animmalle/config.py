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
    """Lit le YAML central ; message unique si le fichier est absent ou illisible."""
    try:
        with Path(path).open(encoding='utf-8') as stream:
            return yaml.safe_load(stream)
    except (OSError, yaml.YAMLError):
        raise ValueError('Configuration YAML centrale absente ou illisible.') from None


def _http_url(value, *, origin_only=False, allow_query=True):
    """Vrai si value est une adresse HTTP(S) sans identifiants ni fragment.

    origin_only : refuse aussi tout chemin autre que « / » (et toute requête) ;
    allow_query : accepte ou non une requête (?…) quand origin_only est faux."""
    parsed = urlsplit(value) if isinstance(value, str) else None
    if not parsed or parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.username or parsed.fragment:
        return False
    if origin_only:
        return not parsed.query and parsed.path in ('', '/')
    return allow_query or not parsed.query


def _https_or_dev(url, allow_http):
    parts = urlsplit(url)
    return parts.scheme == 'https' or (allow_http and parts.hostname in ('localhost', '127.0.0.1', '::1'))


def _is_bool(value):
    return type(value) is bool


def _is_int(value, low, high=None):
    """Entier strict (les booléens sont refusés) dans [low, high]."""
    return type(value) is int and value >= low and (high is None or value <= high)


def _is_port(value):
    return _is_int(value, 1, 65535)


def _is_str_list(value):
    return isinstance(value, list) and all(isinstance(x, str) for x in value)


def _single_line(value):
    return isinstance(value, str) and '\n' not in value and '\r' not in value


def _check_secret(value, name):
    """Refuse un secret trop court ou resté à une valeur d'exemple (« REMPLACER… », « changeme »…)."""
    if (
        not isinstance(value, str)
        or len(value) < SECRET_MIN_LENGTH
        or value.strip().upper().replace(' ', '').startswith(PLACEHOLDER_PREFIXES)
    ):
        raise ValueError(f'{name} : secret de {SECRET_MIN_LENGTH} caractères minimum, sans valeur d’exemple, requis.')


def _section(data, name):
    value = data.get(name, {})
    if not isinstance(value, dict):
        raise ValueError(f'Configuration {name} invalide.')
    return value


# --- Connexion à la base ------------------------------------------------------------------


def load_database_url(path=CONFIG_PATH):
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
    secret = backend.get('secret_key')
    if not isinstance(secret, str) or len(secret) < 32 or secret.startswith('REMPLACER'):
        raise ValueError('backend.secret_key : secret aléatoire de 32 caractères minimum requis.')


def _validate_public(public):
    for key in ('frontend_url', 'api_url'):
        if not _http_url(public.get(key), origin_only=True):
            raise ValueError(f'public.{key} doit être une origine HTTP(S).')


def _validate_cookies_and_limits(backend):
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
    for key in ('x_for', 'x_proto', 'x_host', 'x_port', 'x_prefix'):
        if not _is_int(proxy.get(key), 0, 10):
            raise ValueError(f'proxy.{key} invalide.')


def _validate_local_auth(auth):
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
    if auth.get('mode') not in ('ldap', 'local') or not _is_str_list(auth.get('admin_groups')):
        raise ValueError('Configuration auth invalide.')
    if 'thesaurus_groups' in auth and not _is_str_list(auth['thesaurus_groups']):
        raise ValueError('auth.thesaurus_groups invalide.')
    if auth['mode'] == 'local':
        _validate_local_auth(auth)
    else:
        _validate_ldap_auth(auth)


def validate_oidc(auth, public):
    """Complète et valide auth.oidc (facultatif) ; désactivé si discovery_url ou client_id est vide."""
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
        'provider_name', 'discovery_url', 'client_id', 'client_secret', 'scope', 'redirect_uri', 'login_claim', 'issuer'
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
    """Rend absolus les chemins du YAML (relatifs à la racine du dépôt) et refuse le dossier historique."""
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
    extensions = backend.get('allowed_extensions')
    if (
        not isinstance(extensions, list)
        or not extensions
        or not all(isinstance(x, str) and x.isalnum() for x in extensions)
    ):
        raise ValueError('backend.allowed_extensions invalide.')


def _validate_gunicorn(gunicorn):
    if (
        not isinstance(gunicorn.get('bind'), str)
        or not gunicorn['bind']
        or not all(_is_int(gunicorn.get(k), 1) for k in ('workers', 'timeout'))
    ):
        raise ValueError('Configuration gunicorn invalide.')


def _validate_limits(backend, gunicorn):
    """Limites des traitements lourds (conversions, transcodages, export, caches), avec valeurs par défaut."""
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
    """TaxHub est facultatif : adresse absente ou vide = fonction désactivée (api_url vaut alors '')."""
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
    if not _is_bool(taxhub.setdefault('allow_private_network', False)):
        raise ValueError('taxhub.allow_private_network doit être un booléen.')


def _validate_mail(data):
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
    """Valide les paramètres applicatifs ; aucune valeur secrète par défaut."""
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
