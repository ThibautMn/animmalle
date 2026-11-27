"""Authentification (annuaire, comptes extérieurs), droits et session signée."""
import secrets
import ssl

from flask import current_app, g, request, session, abort
from werkzeug.security import check_password_hash


def directory_tls(cfg):
    import ldap3
    return ldap3.Tls(validate=ssl.CERT_REQUIRED, ca_certs_file=cfg.get('ca_certs_file') or None)


def close_directory(connection):
    import ldap3
    if connection is not None:
        try:
            connection.unbind()
        except (ldap3.core.exceptions.LDAPException, OSError):
            pass


def search_directory_user(connection, cfg, login):
    """Entrée unique de l'annuaire pour ce login, sous la forme {name, groups[, email]}, sinon None."""
    from ldap3.utils.conv import escape_filter_chars
    from ldap3.utils.dn import parse_dn
    if not connection.search(cfg['base_dn'], f"({cfg['login_attribute']}={escape_filter_chars(login)})",
                             attributes=[cfg['name_attribute'], cfg['group_attribute'], mail_attribute(cfg)],
                             size_limit=2):
        return None
    if len(connection.entries) != 1:
        return None
    data = connection.entries[0].entry_attributes_as_dict
    names = data.get(cfg['name_attribute'], [])
    if not names or len(str(names[0])) > 100:
        return None
    groups = [parse_dn(value)[0][1] for value in data.get(cfg['group_attribute'], [])]
    return with_email({'name': str(names[0]), 'groups': groups}, data.get(mail_attribute(cfg), []))


def mail_attribute(cfg):
    return cfg.get('mail_attribute') or 'mail'


def with_email(user, values):
    if values and values[0]:
        user['email'] = str(values[0])
    return user


def local_user(user):
    return with_email({'name': user['name'], 'groups': user['groups']}, [user.get('email')])


def authenticate(login, password):
    config = current_app.extensions['settings']['auth']
    if config['mode'] == 'local':
        for user in config['users']:
            if secrets.compare_digest(user['login'], login) and check_password_hash(user['password_hash'], password):
                return local_user(user)
        return None
    import ldap3
    from ldap3.utils.dn import escape_rdn
    cfg = config['ldap']
    connection = None
    try:
        server = ldap3.Server(cfg['host'], port=cfg['port'], use_ssl=cfg['ssl'],
                              tls=directory_tls(cfg) if cfg['ssl'] or cfg.get('start_tls', True) else None,
                              connect_timeout=cfg['timeout'])
        connection = ldap3.Connection(server, user=cfg['user_dn'].replace('{login}', escape_rdn(login)),
                                      password=password, receive_timeout=cfg['timeout'], auto_referrals=False)
        if not cfg['ssl'] and cfg.get('start_tls', True):
            connection.open()
            if not connection.start_tls():
                abort(503, description='Connexion TLS à l’annuaire impossible.')
        if not connection.bind():
            return None
        return search_directory_user(connection, cfg, login)
    except (ldap3.core.exceptions.LDAPException, ValueError, OSError):
        abort(503, description='Annuaire indisponible.')
    finally:
        close_directory(connection)


def lookup_user(login):
    """Compte correspondant à un login déjà authentifié par OpenID, sans mot de passe ; None si inconnu."""
    config = current_app.extensions['settings']['auth']
    if config['mode'] == 'local':
        for user in config['users']:
            if secrets.compare_digest(user['login'], login):
                return local_user(user)
        return None
    import ldap3
    cfg = config['ldap']
    connection = None
    try:
        server = ldap3.Server(cfg['host'], port=cfg['port'], use_ssl=cfg['ssl'],
                              tls=directory_tls(cfg) if cfg['ssl'] or cfg.get('start_tls', True) else None,
                              connect_timeout=cfg['timeout'])
        connection = ldap3.Connection(server, user=cfg['service_bind_dn'], password=cfg['service_password'],
                                      receive_timeout=cfg['timeout'], auto_referrals=False)
        if not cfg['ssl'] and cfg.get('start_tls', True):
            connection.open()
            if not connection.start_tls():
                abort(503, description='Connexion TLS à l’annuaire impossible.')
        if not connection.bind():
            abort(503, description='Annuaire indisponible.')
        return search_directory_user(connection, cfg, login)
    except (ldap3.core.exceptions.LDAPException, ValueError, OSError):
        abort(503, description='Annuaire indisponible.')
    finally:
        close_directory(connection)


# Routes accessibles sans session.
PUBLIC_PATHS = frozenset({'/api/auth/login', '/api/auth/session', '/api/auth/oidc/config', '/api/auth/oidc/authorize',
                          '/api/auth/oidc/callback', '/api/auth/password/forgot', '/api/auth/password/reset'})


def install_auth(app):
    @app.before_request
    def guard():
        if not request.path.startswith('/api/') or request.path == '/api/health' or request.method == 'OPTIONS':
            return
        origin = request.headers.get('Origin')
        allowed = {app.extensions['settings']['public'][key].rstrip('/') for key in ('frontend_url', 'api_url')}
        if origin and origin not in allowed:
            abort(403, description='Origine refusée.')
        if 'csrf_token' not in session:
            session['csrf_token'] = secrets.token_urlsafe(32)
        safe = request.method in ('GET', 'HEAD', 'OPTIONS')
        if not safe:
            token = request.headers.get('X-CSRF-Token', '')
            if not secrets.compare_digest(token, session['csrf_token']):
                abort(403, description='Jeton CSRF manquant ou invalide.')
        if request.path in PUBLIC_PATHS:
            return
        if not load_user():
            abort(401, description='Authentification requise.')
        # Un visiteur consulte et télécharge : aucune écriture, quelle que soit la route.
        if not safe and g.role == 'visiteur' and request.path != '/api/auth/logout':
            abort(403, description='Votre compte permet uniquement de consulter et de télécharger.')


def load_user():
    """Relit le compte de la session à chaque requête : un changement de droits est immédiat.

    Renseigne `g` et renvoie True ; False sans session valable (compte supprimé, mot de passe changé).
    """
    from .accounts import ADMIN, effective_role
    from .models import Utilisateur
    user = session.get('user')
    if not user or 'id' not in user:
        return False
    account = g.db.get(Utilisateur, user['id'])
    if account is None or account.version_session != user.get('version'):
        return False
    g.account = account
    g.user = {'id': account.id, 'name': account.nom, 'groups': user['groups']}
    g.role = effective_role(account)
    g.is_admin = g.role == ADMIN
    # Un administrateur désigné dans l'application a tous les droits ; sinon les groupes du thésaurus décident.
    auth = current_app.extensions['settings']['auth']
    g.can_edit_thesaurus = g.role != 'visiteur' and (
        account.role == ADMIN or bool(set(user['groups']) & set(auth.get('thesaurus_groups', auth['admin_groups']))))
    return True


def login_user(account, groups=()):
    session.clear()
    session['user'] = {'id': account.id, 'name': account.nom, 'groups': list(groups), 'version': account.version_session}
    session['csrf_token'] = secrets.token_urlsafe(32)
    session.permanent = True


def require_thesaurus_editor():
    if not g.can_edit_thesaurus:
        abort(403, description='Droits de modification du thésaurus requis.')


def require_admin():
    if not g.is_admin:
        abort(403, description='Droits administrateur requis.')


def directory_has(field, value):
    """L'annuaire contient-il une entrée avec cette adresse (`email`) ou ce nom (`name`) ?

    Tous les objets sous `base_dn` sont examinés (personnes, mais aussi groupes dotés d'une adresse).
    Sans réponse fiable, la requête échoue : aucun compte extérieur n'est créé sans ce contrôle.
    """
    config = current_app.extensions['settings']['auth']
    if config['mode'] == 'local':
        return any(str(user.get(field) or '').casefold() == value.casefold() for user in config['users'])
    cfg = config['ldap']
    if not cfg.get('service_bind_dn') or not cfg.get('service_password'):
        abort(503, description='Vérification impossible : compte de lecture LDAP (service_bind_dn) non configuré.')
    import ldap3
    from ldap3.utils.conv import escape_filter_chars
    attribute = mail_attribute(cfg) if field == 'email' else cfg['name_attribute']
    connection = None
    try:
        server = ldap3.Server(cfg['host'], port=cfg['port'], use_ssl=cfg['ssl'],
                              tls=directory_tls(cfg) if cfg['ssl'] or cfg.get('start_tls', True) else None,
                              connect_timeout=cfg['timeout'])
        connection = ldap3.Connection(server, user=cfg['service_bind_dn'], password=cfg['service_password'],
                                      receive_timeout=cfg['timeout'], auto_referrals=False)
        if not cfg['ssl'] and cfg.get('start_tls', True):
            connection.open()
            if not connection.start_tls():
                abort(503, description='Connexion TLS à l’annuaire impossible.')
        if not connection.bind():
            abort(503, description='Annuaire indisponible.')
        if connection.search(cfg['base_dn'], f'({attribute}={escape_filter_chars(value)})',
                             attributes=[attribute], size_limit=1):
            return bool(connection.entries)
        # 0 : aucun résultat ; 4 : limite de taille atteinte, donc au moins une entrée.
        result = connection.result.get('result')
        if result not in (0, 4):
            abort(503, description='Annuaire indisponible.')
        return result == 4
    except (ldap3.core.exceptions.LDAPException, ValueError, OSError):
        abort(503, description='Annuaire indisponible.')
    finally:
        close_directory(connection)


def directory_users(prefix):
    """Autocomplétion LDAP facultative avec un compte de lecture dédié."""
    config = current_app.extensions['settings']['auth']
    if config['mode'] == 'local':
        return sorted({u['name'] for u in config['users'] if u['name'].casefold().startswith(prefix.casefold())})[:100]
    cfg = config['ldap']
    if not cfg.get('service_bind_dn') or not cfg.get('service_password'):
        return None
    import ldap3
    from ldap3.utils.conv import escape_filter_chars
    connection = None
    try:
        server = ldap3.Server(cfg['host'], port=cfg['port'], use_ssl=cfg['ssl'],
                              tls=directory_tls(cfg) if cfg['ssl'] or cfg.get('start_tls', True) else None,
                              connect_timeout=cfg['timeout'])
        connection = ldap3.Connection(server, user=cfg['service_bind_dn'], password=cfg['service_password'],
                                      receive_timeout=cfg['timeout'], auto_referrals=False)
        if not cfg['ssl'] and cfg.get('start_tls', True):
            connection.open()
            if not connection.start_tls():
                abort(503, description='Connexion TLS à l’annuaire impossible.')
        if not connection.bind():
            abort(503, description='Annuaire indisponible.')
        if not connection.search(cfg['base_dn'], f"({cfg['name_attribute']}={escape_filter_chars(prefix)}*)",
                                 attributes=[cfg['name_attribute']], size_limit=100):
            if connection.result.get('result') not in (0, 4):
                abort(503, description='Annuaire indisponible.')
        return sorted({str(entry[cfg['name_attribute']]) for entry in connection.entries})
    except (ldap3.core.exceptions.LDAPException, ValueError, OSError):
        abort(503, description='Annuaire indisponible.')
    finally:
        close_directory(connection)
