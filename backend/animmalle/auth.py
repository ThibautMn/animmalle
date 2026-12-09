"""Authentification (annuaire, comptes extérieurs), droits et session signée."""

import secrets
import ssl
import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from functools import cache

from flask import abort, current_app, g, request, session
from sqlalchemy import delete
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash


def directory_tls(cfg):
    """Construit la configuration TLS de l'annuaire : certificat du serveur obligatoire.

    Paramètres :
        cfg : section `auth.ldap` ; `ca_certs_file` désigne l'autorité de certification à utiliser.

    Retourne :
        un objet `ldap3.Tls`.
    """
    import ldap3

    return ldap3.Tls(validate=ssl.CERT_REQUIRED, ca_certs_file=cfg.get('ca_certs_file') or None)


def close_directory(connection):
    """Ferme une connexion à l'annuaire en ignorant les erreurs de fermeture.

    Paramètres :
        connection : connexion `ldap3` ou None.

    Retourne :
        rien.
    """
    import ldap3

    if connection is not None:
        try:
            connection.unbind()
        except (ldap3.core.exceptions.LDAPException, OSError):
            pass


@contextmanager
def directory_connection(cfg, user, password, *, strict=True):
    """Ouvre, sécurise (TLS), lie puis ferme une connexion à l'annuaire.

    Toute erreur réseau ou LDAP, y compris dans le corps du `with`, devient un 503 « Annuaire indisponible. ».
    Si l'annuaire refuse la liaison : 503 par défaut ; avec `strict=False`, la connexion fournie est `None`
    (identifiants d'un utilisateur erronés, ce qui n'est pas une panne).

    Paramètres :
        cfg : section `auth.ldap` de la configuration.
        user : DN avec lequel se lier.
        password : mot de passe associé.
        strict : si faux, un refus de liaison fournit None au lieu d'un 503.

    Retourne :
        un gestionnaire de contexte qui fournit la connexion liée (ou None, voir `strict`).
    """
    import ldap3

    connection = None
    try:
        starttls = not cfg['ssl'] and cfg.get('start_tls', True)
        server = ldap3.Server(
            cfg['host'],
            port=cfg['port'],
            use_ssl=cfg['ssl'],
            tls=directory_tls(cfg) if cfg['ssl'] or cfg.get('start_tls', True) else None,
            connect_timeout=cfg['timeout'],
        )
        connection = ldap3.Connection(
            server, user=user, password=password, receive_timeout=cfg['timeout'], auto_referrals=False
        )
        if starttls:
            connection.open()
            if not connection.start_tls():
                abort(503, description='Connexion TLS à l’annuaire impossible.')
        if not connection.bind():
            if strict:
                abort(503, description='Annuaire indisponible.')
            yield None
            return
        yield connection
    except (ldap3.core.exceptions.LDAPException, ValueError, OSError):
        abort(503, description='Annuaire indisponible.')
    finally:
        close_directory(connection)


def service_connection(cfg):
    """Connexion avec le compte de lecture de l'annuaire (`service_bind_dn`).

    Paramètres :
        cfg : section `auth.ldap` de la configuration.

    Retourne :
        un gestionnaire de contexte fournissant la connexion liée.
    """
    return directory_connection(cfg, cfg['service_bind_dn'], cfg['service_password'])


def search_directory_user(connection, cfg, login):
    """Cherche l'entrée unique de l'annuaire correspondant à un login.

    Paramètres :
        connection : connexion `ldap3` déjà liée.
        cfg : section `auth.ldap` de la configuration.
        login : identifiant recherché (échappé pour le filtre LDAP).

    Retourne :
        {name, groups[, email]}, ou None si l'entrée est absente, multiple ou invalide.
    """
    from ldap3.utils.conv import escape_filter_chars
    from ldap3.utils.dn import parse_dn

    if not connection.search(
        cfg['base_dn'],
        f'({cfg["login_attribute"]}={escape_filter_chars(login)})',
        attributes=[cfg['name_attribute'], cfg['group_attribute'], mail_attribute(cfg)],
        size_limit=2,
    ):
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
    """Nom de l'attribut LDAP qui porte l'adresse électronique.

    Paramètres :
        cfg : section `auth.ldap` de la configuration.

    Retourne :
        le nom configuré, ou `mail` par défaut.
    """
    return cfg.get('mail_attribute') or 'mail'


def with_email(user, values):
    """Ajoute l'adresse électronique à un compte si une valeur non vide existe.

    Paramètres :
        user : dictionnaire du compte, modifié en place.
        values : valeurs candidates (la première est utilisée).

    Retourne :
        le même dictionnaire.
    """
    if values and values[0]:
        user['email'] = str(values[0])
    return user


def local_user(user):
    """Convertit un compte local de la configuration en identité applicative.

    Paramètres :
        user : entrée de `auth.users` (nom, groupes, adresse éventuelle).

    Retourne :
        {name, groups[, email]}.
    """
    return with_email({'name': user['name'], 'groups': user['groups']}, [user.get('email')])


def _local_user(config, login, password=None):
    """Compte local de ce login ; si `password` est fourni, il doit aussi correspondre.

    Tous les comptes sont parcourus et un seul hachage est toujours vérifié (factice si le login est inconnu) :
    le temps de réponse ne révèle pas l'existence d'un login.

    Paramètres :
        config : section `auth` de la configuration.
        login : identifiant du compte.
        password : mot de passe à vérifier (None = pas de vérification).

    Retourne :
        l'identité {name, groups[, email]}, ou None si le login est inconnu ou le mot de passe faux.
    """
    found = None
    for user in config['users']:
        if secrets.compare_digest(user['login'], login) and found is None:
            found = user
    if password is None:
        return local_user(found) if found else None
    reference = found['password_hash'] if found else _dummy_hash()
    valid = check_password_hash(reference, password)
    return local_user(found) if found and valid else None


@cache
def _dummy_hash():
    """Hachage factice, produit avec la méthode par défaut (même coût que les hachages des comptes).

    Retourne :
        un hachage de mot de passe aléatoire (mis en cache).
    """
    return generate_password_hash(secrets.token_urlsafe(16))


def authenticate(login, password):
    """Authentifie un utilisateur selon le mode configuré (comptes locaux ou annuaire LDAP).

    Paramètres :
        login : identifiant saisi.
        password : mot de passe saisi.

    Retourne :
        l'identité {name, groups[, email]}, ou None si les identifiants sont refusés.
    """
    config = current_app.extensions['settings']['auth']
    if config['mode'] == 'local':
        return _local_user(config, login, password)
    from ldap3.utils.dn import escape_rdn

    cfg = config['ldap']
    with directory_connection(
        cfg, cfg['user_dn'].replace('{login}', escape_rdn(login)), password, strict=False
    ) as connection:
        return search_directory_user(connection, cfg, login) if connection else None


def lookup_user(login):
    """Compte correspondant à un login déjà authentifié par OpenID, sans mot de passe.

    Paramètres :
        login : identifiant à rechercher.

    Retourne :
        l'identité {name, groups[, email]}, ou None si le login est inconnu.
    """
    config = current_app.extensions['settings']['auth']
    if config['mode'] == 'local':
        return _local_user(config, login)
    cfg = config['ldap']
    with service_connection(cfg) as connection:
        return search_directory_user(connection, cfg, login)


# Routes accessibles sans session.
PUBLIC_PATHS = frozenset(
    {
        '/api/auth/login',
        '/api/auth/session',
        '/api/auth/oidc/config',
        '/api/auth/oidc/authorize',
        '/api/auth/oidc/callback',
        '/api/auth/password/forgot',
        '/api/auth/password/reset',
    }
)


def install_auth(app):
    """Installe la garde d'authentification appliquée à toutes les routes `/api/`.

    Paramètres :
        app : application Flask qui reçoit le hook `before_request`.

    Retourne :
        rien.
    """

    @app.before_request
    def guard():
        """Contrôle chaque requête d'API : origine, jeton CSRF, session valide, interdiction d'écriture pour un
        visiteur.

        Retourne :
            None si la requête peut continuer ; sinon une erreur 401 ou 403 est levée.
        """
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


def _revalidate_groups(user, account):
    """Relit les groupes dans l'annuaire toutes les `groups_revalidate_minutes` ; False si le compte a disparu.

    Seuls les comptes de l'annuaire (login mémorisé dans la session) sont concernés. Une panne de l'annuaire, ou
    un LDAP sans compte de lecture, laisse les groupes de la session : la durée absolue reste alors la limite.

    Paramètres :
        user : contenu de la session (`session['user']`).
        account : compte `Utilisateur` correspondant.

    Retourne :
        True si la session peut continuer, False si le compte n'existe plus dans l'annuaire.
    """
    login = user.get('login')
    if not login or account.origine != 'annuaire':
        return True
    period = current_app.extensions['settings']['backend']['groups_revalidate_minutes'] * 60
    if time.time() - user.get('checked', 0) < period:
        return True
    auth = current_app.extensions['settings']['auth']
    ldap = auth.get('ldap', {})
    if auth['mode'] != 'local' and not (ldap.get('service_bind_dn') and ldap.get('service_password')):
        return True
    try:
        fresh = lookup_user(login)
    except HTTPException:
        current_app.logger.warning('Relecture des groupes impossible : annuaire indisponible.')
        fresh = user
    if fresh is None:
        current_app.logger.warning('Session fermée : le compte n’existe plus dans l’annuaire.')
        return False
    session['user'] = {**user, 'groups': list(fresh['groups']), 'checked': int(time.time())}
    return True


def _session_alive(user):
    """Vérifie que la durée absolue n'est pas dépassée et que l'identifiant de session n'est pas révoqué.

    Paramètres :
        user : contenu de la session (`session['user']`).

    Retourne :
        True si la session est encore valable.
    """
    from .models import SessionRevoquee

    sid, started = user.get('sid'), user.get('auth_time')
    if not sid or not isinstance(started, int):
        return False  # session émise avant l'introduction de ces champs : nouvelle connexion
    hours = current_app.extensions['settings']['backend']['session_absolute_hours']
    if time.time() - started > hours * 3600:
        return False
    return g.db.get(SessionRevoquee, sid) is None


def load_user():
    """Relit le compte de la session à chaque requête : un changement de droits est immédiat.

    Renseigne `g` (`account`, `user`, `role`, `is_admin`, `can_edit_thesaurus`).

    Retourne :
        True si la session est valable ; False sinon (compte supprimé, mot de passe changé, session révoquée ou
        plus ancienne que la durée absolue, compte disparu de l'annuaire).
    """
    from .accounts import ADMIN, effective_role
    from .models import Utilisateur

    user = session.get('user')
    if not user or 'id' not in user:
        return False
    account = g.db.get(Utilisateur, user['id'])
    if account is None or account.version_session != user.get('version') or not _session_alive(user):
        return False
    if not _revalidate_groups(user, account):
        session.pop('user', None)
        return False
    user = session['user']
    g.account = account
    g.user = {'id': account.id, 'name': account.nom, 'groups': user['groups']}
    g.role = effective_role(account)
    g.is_admin = g.role == ADMIN
    # Un administrateur désigné dans l'application a tous les droits ; sinon les groupes du thésaurus décident.
    auth = current_app.extensions['settings']['auth']
    g.can_edit_thesaurus = g.role != 'visiteur' and (
        account.role == ADMIN or bool(set(user['groups']) & set(auth.get('thesaurus_groups', auth['admin_groups'])))
    )
    return True


def login_user(account, groups=(), login=None):
    """Ouvre une session neuve : identifiant aléatoire, date de connexion et, pour l'annuaire, le login relu.

    Paramètres :
        account : compte `Utilisateur` qui se connecte.
        groups : groupes issus de l'annuaire ou de la configuration.
        login : identifiant de l'annuaire, mémorisé pour la relecture périodique des groupes.

    Retourne :
        rien ; la session et un nouveau jeton CSRF sont renseignés.
    """
    session.clear()
    now = int(time.time())
    session['user'] = {
        'id': account.id,
        'name': account.nom,
        'groups': list(groups),
        'version': account.version_session,
        'sid': secrets.token_urlsafe(32),
        'auth_time': now,
        'checked': now,
        'login': login,
    }
    session['csrf_token'] = secrets.token_urlsafe(32)
    session.permanent = True


def revoke_session():
    """Inscrit la session courante comme révoquée (jusqu'à la fin de sa durée absolue) puis vide le cookie.

    Retourne :
        rien.
    """
    from .models import SessionRevoquee

    user = session.get('user') or {}
    if user.get('sid') and isinstance(user.get('auth_time'), int):
        hours = current_app.extensions['settings']['backend']['session_absolute_hours']
        expire = datetime.fromtimestamp(user['auth_time'], UTC).replace(tzinfo=None) + timedelta(hours=hours)
        current = datetime.now(UTC).replace(tzinfo=None)
        g.db.execute(delete(SessionRevoquee).where(SessionRevoquee.expire <= current))
        if g.db.get(SessionRevoquee, user['sid']) is None:
            g.db.add(SessionRevoquee(sid=user['sid'], expire=expire))
        g.db.commit()
    session.clear()


def require_thesaurus_editor():
    """Exige le droit de modifier le thésaurus.

    Retourne :
        rien ; lève une erreur 403 sinon.
    """
    if not g.can_edit_thesaurus:
        abort(403, description='Droits de modification du thésaurus requis.')


def require_admin():
    """Exige le rôle administrateur.

    Retourne :
        rien ; lève une erreur 403 sinon.
    """
    if not g.is_admin:
        abort(403, description='Droits administrateur requis.')


def directory_has(field, value):
    """Indique si l'annuaire contient une entrée avec cette adresse (`email`) ou ce nom (`name`).

    Tous les objets sous `base_dn` sont examinés (personnes, mais aussi groupes dotés d'une adresse).
    Sans réponse fiable, la requête échoue : aucun compte extérieur n'est créé sans ce contrôle.

    Paramètres :
        field : `email` ou `name`, selon l'attribut à comparer.
        value : valeur recherchée.

    Retourne :
        True si une entrée existe ; erreur 503 si l'annuaire ne répond pas de façon fiable.
    """
    config = current_app.extensions['settings']['auth']
    if config['mode'] == 'local':
        return any(str(user.get(field) or '').casefold() == value.casefold() for user in config['users'])
    cfg = config['ldap']
    if not cfg.get('service_bind_dn') or not cfg.get('service_password'):
        abort(503, description='Vérification impossible : compte de lecture LDAP (service_bind_dn) non configuré.')
    from ldap3.utils.conv import escape_filter_chars

    attribute = mail_attribute(cfg) if field == 'email' else cfg['name_attribute']
    with service_connection(cfg) as connection:
        if connection.search(
            cfg['base_dn'], f'({attribute}={escape_filter_chars(value)})', attributes=[attribute], size_limit=1
        ):
            return bool(connection.entries)
        # 0 : aucun résultat ; 4 : limite de taille atteinte, donc au moins une entrée.
        result = connection.result.get('result')
        if result not in (0, 4):
            abort(503, description='Annuaire indisponible.')
        return result == 4


def directory_users(prefix):
    """Autocomplétion des noms de l'annuaire (LDAP avec un compte de lecture dédié, ou comptes locaux).

    Paramètres :
        prefix : début du nom recherché.

    Retourne :
        la liste triée des noms (100 au plus pour les comptes locaux), ou None si la recherche LDAP n'est pas
        configurée.
    """
    config = current_app.extensions['settings']['auth']
    if config['mode'] == 'local':
        return sorted({u['name'] for u in config['users'] if u['name'].casefold().startswith(prefix.casefold())})[:100]
    cfg = config['ldap']
    if not cfg.get('service_bind_dn') or not cfg.get('service_password'):
        return None
    from ldap3.utils.conv import escape_filter_chars

    with service_connection(cfg) as connection:
        if not connection.search(
            cfg['base_dn'],
            f'({cfg["name_attribute"]}={escape_filter_chars(prefix)}*)',
            attributes=[cfg['name_attribute']],
            size_limit=100,
        ):
            if connection.result.get('result') not in (0, 4):
                abort(503, description='Annuaire indisponible.')
        return sorted({str(entry[cfg['name_attribute']]) for entry in connection.entries})
