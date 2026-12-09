"""Session, connexion locale/annuaire et OpenID."""

from flask import Blueprint, abort, current_app, g, request, session
from marshmallow import ValidationError

from .. import accounts as acc
from .. import oidc, ratelimit
from ..auth import authenticate, load_user, login_user, lookup_user, revoke_session
from ..constants import EVENT_CONNEXION
from ..schemas import LoginSchema, OidcCallbackSchema
from .params import lenient_payload, payload, track

bp = Blueprint('auth', __name__)


@bp.get('/auth/session')
def auth_session():
    """État de la session courante : utilisateur, rôle, droits et jeton CSRF.

    Retourne :
        {'user', 'role', 'is_admin', 'can_edit_thesaurus', 'csrf_token'} ; `user` vaut None sans session valable.
    """
    if not load_user():
        return {
            'user': None,
            'role': None,
            'is_admin': False,
            'can_edit_thesaurus': False,
            'csrf_token': session['csrf_token'],
        }
    return {
        'user': g.user,
        'role': g.role,
        'is_admin': g.is_admin,
        'can_edit_thesaurus': g.can_edit_thesaurus,
        'csrf_token': session['csrf_token'],
    }


def refuse_login(login):
    """Compte l'échec puis répond 401, sans distinguer un login inconnu d'un mot de passe erroné.

    Paramètres :
        login : identifiant saisi.

    Retourne :
        rien ; lève toujours une erreur 401.
    """
    ratelimit.record_failure(login)
    abort(401, description='Identifiants invalides.')


@bp.post('/auth/login')
def login():
    """Connexion par identifiant et mot de passe (compte extérieur, comptes locaux ou annuaire), avec limitation de
    débit.

    Corps JSON : login, password.

    Retourne :
        l'état de la session (voir `auth_session`) ; erreur 401 si les identifiants sont refusés, 403 si seule la
        connexion OpenID est permise.
    """
    data = payload(LoginSchema())
    login = data['login'].strip()
    ratelimit.check_login(login)
    # Les comptes extérieurs (identifiés par leur adresse) ne passent jamais par l'annuaire ni par OpenID.
    account = acc.external_by_email(login)
    if account is not None:
        if not acc.check_external(account, data['password']):
            refuse_login(login)
        login_user(account)
    else:
        if oidc.only_oidc():
            if '@' in login:
                refuse_login(login)
            abort(403, description='Connexion par mot de passe désactivée.')
        user = authenticate(login, data['password'])
        if not user:
            refuse_login(login)
        login_user(acc.sync_directory(login, user), user['groups'], login)
    ratelimit.clear_login(login)
    track(EVENT_CONNEXION)
    return auth_session()


@bp.get('/auth/oidc/config')
def oidc_config():
    """Configuration OpenID publique (sans secret) nécessaire au frontend.

    Retourne :
        {'enabled', 'provider', 'only', 'authorization_origin', 'allow_http'}.
    """
    cfg = oidc.settings()
    return {
        'enabled': oidc.is_enabled(),
        'provider': cfg['provider_name'],
        'only': oidc.only_oidc(),
        # origine attendue de l'URL d'autorisation : le frontend refuse toute autre redirection
        'authorization_origin': oidc.authorization_origin(),
        'allow_http': bool(cfg['allow_http']),
    }


def _log_oidc_failure(step, error):
    """Journalise la cause d'une indisponibilité du fournisseur, pour l'administrateur : type et message, jamais de
    secret.

    Paramètres :
        step : étape en échec (`authorize` ou `callback`).
        error : exception rencontrée.

    Retourne :
        rien.
    """
    current_app.logger.warning('OpenID %s impossible : %s: %s', step, type(error).__name__, str(error)[:300])


@bp.get('/auth/oidc/authorize')
def oidc_authorize():
    """Adresse d'autorisation du fournisseur ; `state` et code_verifier PKCE restent côté navigateur (seule
    l'empreinte est transmise).

    Paramètres (requête) :
        state : valeur anti-falsification.
        code_challenge : empreinte PKCE.
        silent : `1` pour une tentative sans page de connexion.

    Retourne :
        {'url': adresse de redirection} ; erreur 400 si la demande est invalide, 503 si le fournisseur est indisponible.
    """
    state = request.args.get('state', '')
    challenge = request.args.get('code_challenge', '')
    if not oidc.is_enabled() or not oidc.RE_STATE.match(state) or not oidc.RE_CHALLENGE.match(challenge):
        abort(400, description='Connexion OpenID indisponible.')
    try:
        return {'url': oidc.authorize_url(state, challenge, request.args.get('silent') == '1')}
    except (OSError, ValueError, KeyError) as error:
        _log_oidc_failure('authorize', error)
        abort(503, description='Fournisseur OpenID indisponible.')


@bp.post('/auth/oidc/callback')
def oidc_callback():
    """Termine la connexion OpenID : échange le code, retrouve le compte puis ouvre la session.

    Corps JSON : code, code_verifier.

    Retourne :
        l'état de la session (voir `auth_session`) ; erreurs 400, 401, 403 ou 503 selon la cause.
    """
    try:
        data = lenient_payload(OidcCallbackSchema())
    except ValidationError:
        data = None
    if not oidc.is_enabled() or data is None:
        abort(400, description='Connexion OpenID indisponible.')
    ratelimit.check_login()
    code, verifier = data['code'], data['code_verifier']
    try:
        login = oidc.login_from_claims(oidc.exchange_code(code, verifier))
    except oidc.InvalidOidcAuth:
        ratelimit.record_failure()
        abort(401, description='Connexion OpenID refusée.')
    except (OSError, ValueError, KeyError) as error:
        _log_oidc_failure('callback', error)
        abort(503, description='Fournisseur OpenID indisponible.')
    user = lookup_user(login) if login else None
    if not user:
        current_app.logger.warning('Connexion OpenID refusée : aucun compte pour le login reçu.')
        ratelimit.record_failure()
        abort(403, description='Votre compte n’a pas été trouvé.')
    login_user(acc.sync_directory(login, user), user['groups'], login)
    track(EVENT_CONNEXION)
    return auth_session()


@bp.post('/auth/logout')
def logout():
    """Ferme la session (révoquée côté serveur).

    Retourne :
        une réponse vide, code 204.
    """
    revoke_session()
    return '', 204
