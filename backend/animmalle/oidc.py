"""Connexion OpenID Connect (flux « authorization code » avec PKCE).

Le navigateur est redirigé vers le fournisseur, qui renvoie un `code` sur
`auth.oidc.redirect_uri` (page du frontend). Le frontend transmet ce code au
backend, qui l'échange contre un jeton avec le secret client (qui ne quitte
jamais le serveur), puis lit les informations de l'utilisateur sur le point
d'accès userinfo. Le compte est ensuite cherché par login dans la configuration
locale ou l'annuaire LDAP : aucun compte n'est créé, un inconnu est refusé.
"""

import base64
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from flask import current_app

TIMEOUT = 10
DISCOVERY_TTL = 3600
WELL_KNOWN = '/.well-known/openid-configuration'
ENDPOINTS = ('authorization_endpoint', 'token_endpoint', 'userinfo_endpoint')
LOCAL_HOSTS = ('localhost', '127.0.0.1', '::1')
# PKCE (RFC 7636) : empreinte SHA-256 en base64url, code_verifier de 43 à 128 caractères
RE_CHALLENGE = re.compile(r'^[A-Za-z0-9_-]{43}$')
RE_VERIFIER = re.compile(r'^[A-Za-z0-9._~-]{43,128}$')
RE_STATE = re.compile(r'^[A-Za-z0-9._~-]{8,128}$')

_discovery = {}


class InvalidOidcAuth(Exception):
    """Code refusé par le fournisseur."""


def settings():
    """Section `auth.oidc` de la configuration.

    Retourne :
        le dictionnaire de configuration OpenID validé.
    """
    return current_app.extensions['settings']['auth']['oidc']


def is_enabled():
    """Indique si la connexion OpenID est configurée.

    Retourne :
        True si l'adresse de découverte et l'identifiant client sont renseignés.
    """
    cfg = settings()
    return bool(cfg['discovery_url'] and cfg['client_id'])


def only_oidc():
    """Connexion par le fournisseur uniquement ; sans effet si OIDC est désactivé.

    Retourne :
        True si le formulaire local est désactivé au profit d'OpenID.
    """
    return is_enabled() and settings()['only_oidc_connexion']


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Une redirection ferait partir le secret client ou le code vers une adresse non vérifiée."""

    def redirect_request(self, *args, **kwargs):
        """Refuse de suivre toute redirection.

        Paramètres :
            *args : arguments de `urllib` (non utilisés).
            **kwargs : options de `urllib` (non utilisées).

        Retourne :
            None (pas de nouvelle requête).
        """
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def _http_json(req):
    """Exécute une requête HTTP et décode la réponse JSON (sans suivre de redirection).

    Paramètres :
        req : adresse (texte) ou objet `Request` urllib.

    Retourne :
        le document JSON (dictionnaire).

    Lève :
        ValueError si la réponse n'est pas un objet JSON ; erreurs réseau de `urllib` sinon.
    """
    with _opener.open(req, timeout=TIMEOUT) as response:
        document = json.loads(response.read().decode('utf-8'))
    if not isinstance(document, dict):
        raise ValueError('Réponse OpenID invalide.')
    return document


def _origin(url):
    """Origine d'une adresse.

    Paramètres :
        url : adresse HTTP(S).

    Retourne :
        le couple (schéma, hôte:port en minuscules).
    """
    parts = urllib.parse.urlsplit(url)
    return parts.scheme, parts.netloc.lower()


def _secure(url, cfg):
    """https obligatoire ; http seulement vers localhost si `allow_http` (développement).

    Paramètres :
        url : adresse à tester.
        cfg : configuration OpenID.

    Retourne :
        True si l'adresse est acceptable.
    """
    if not isinstance(url, str):
        return False
    parts = urllib.parse.urlsplit(url)
    if parts.username or parts.fragment or not parts.netloc:
        return False
    if parts.scheme == 'https':
        return True
    return parts.scheme == 'http' and cfg['allow_http'] and parts.hostname in LOCAL_HOSTS


def expected_issuer(cfg):
    """Émetteur attendu : `auth.oidc.issuer` s'il est déclaré, sinon l'adresse de découverte sans son suffixe.

    Paramètres :
        cfg : configuration OpenID.

    Retourne :
        l'adresse de l'émetteur, sans « / » final.
    """
    if cfg.get('issuer'):
        return cfg['issuer'].rstrip('/')
    url = cfg['discovery_url'].split('?')[0]
    return (url[: -len(WELL_KNOWN)] if url.endswith(WELL_KNOWN) else url).rstrip('/')


def check_discovery(document, cfg):
    """Vérifie qu'un document de découverte reste dans le cadre configuré (émetteur et origines des points d'accès).

    Paramètres :
        document : document de découverte décodé.
        cfg : configuration OpenID.

    Retourne :
        le même document.

    Lève :
        ValueError si l'émetteur ou un point d'accès est refusé.
    """
    issuer = document.get('issuer')
    if not isinstance(issuer, str) or issuer.rstrip('/') != expected_issuer(cfg):
        raise ValueError('Émetteur OpenID inattendu.')
    allowed = {_origin(cfg['discovery_url'])} | {_origin(url) for url in cfg['endpoint_origins']}
    for key in ENDPOINTS:
        url = document.get(key)
        if not _secure(url, cfg) or _origin(url) not in allowed:
            raise ValueError(f'Point d’accès OpenID refusé : {key}.')
    return document


def discovery():
    """Document de découverte vérifié, relu au plus toutes les heures (par processus et par URL).

    Retourne :
        le document de découverte (dictionnaire).

    Lève :
        ValueError si l'adresse ou le document est refusé.
    """
    cfg = settings()
    url = cfg['discovery_url']
    cached = _discovery.get(url)
    if cached and time.monotonic() - cached[0] < DISCOVERY_TTL:
        return cached[1]
    if not _secure(url, cfg):
        raise ValueError('Adresse de découverte OpenID refusée.')
    document = check_discovery(_http_json(url), cfg)
    _discovery[url] = (time.monotonic(), document)
    return document


def _b64_json(part):
    """Décode un segment base64url contenant du JSON (partie d'un jeton).

    Paramètres :
        part : segment encodé.

    Retourne :
        l'objet JSON décodé.
    """
    return json.loads(base64.urlsafe_b64decode(part + '=' * (-len(part) % 4)))


def check_id_token(id_token, cfg, userinfo):
    """Contrôle `iss`, `aud`, `exp` et `sub` d'un id_token reçu directement du point d'accès jeton (TLS).

    La signature n'est pas vérifiée (OIDC Core 3.1.3.7 l'autorise dans ce cas) : le jeton ne sert qu'à recouper
    les informations du userinfo, qui restent la source du compte.

    Paramètres :
        id_token : jeton d'identité reçu.
        cfg : configuration OpenID.
        userinfo : informations de l'utilisateur, dont `sub` doit correspondre.

    Retourne :
        rien.

    Lève :
        InvalidOidcAuth si le jeton est illisible ou incohérent.
    """
    try:
        claims = _b64_json(id_token.split('.')[1])
    except (AttributeError, IndexError, ValueError):
        raise InvalidOidcAuth from None
    audience = claims.get('aud')
    audiences = audience if isinstance(audience, list) else [audience]
    exp = claims.get('exp')
    if (
        not isinstance(claims.get('iss'), str)
        or claims['iss'].rstrip('/') != expected_issuer(cfg)
        or cfg['client_id'] not in audiences
        or type(exp) not in (int, float)
        or exp < time.time()
        or (userinfo.get('sub') is not None and userinfo.get('sub') != claims.get('sub'))
    ):
        raise InvalidOidcAuth


def authorize_url(state, code_challenge, silent=False):
    """Construit l'adresse d'autorisation du fournisseur (flux « authorization code » avec PKCE).

    Paramètres :
        state : valeur anti-falsification renvoyée telle quelle par le fournisseur.
        code_challenge : empreinte PKCE du `code_verifier`.
        silent : prompt=none, le fournisseur ne montre aucune page et renvoie un code ou une erreur.

    Retourne :
        l'adresse vers laquelle rediriger le navigateur.
    """
    cfg = settings()
    params = {
        'response_type': 'code',
        'client_id': cfg['client_id'],
        'redirect_uri': cfg['redirect_uri'],
        'scope': cfg['scope'],
        'state': state,
        'code_challenge': code_challenge,
        'code_challenge_method': 'S256',
    }
    if silent:
        params['prompt'] = 'none'
    return discovery()['authorization_endpoint'] + '?' + urllib.parse.urlencode(params)


def authorization_origin():
    """Origine (schéma://hôte) du point d'autorisation vérifié.

    Retourne :
        l'origine, ou None si OpenID est désactivé ou le fournisseur indisponible.
    """
    if not is_enabled():
        return None
    try:
        scheme, netloc = _origin(discovery()['authorization_endpoint'])
    except (OSError, ValueError, KeyError):
        return None
    return f'{scheme}://{netloc}'


def exchange_code(code, code_verifier):
    """Échange le code d'autorisation contre un jeton, puis lit les informations de l'utilisateur.

    Paramètres :
        code : code reçu du fournisseur.
        code_verifier : secret PKCE correspondant au `code_challenge` de départ.

    Retourne :
        les claims du point d'accès userinfo (dictionnaire).

    Lève :
        InvalidOidcAuth si le fournisseur refuse le code ou répond de façon incomplète.
    """
    cfg = settings()
    disc = discovery()
    form = {
        'grant_type': 'authorization_code',
        'code': code,
        'redirect_uri': cfg['redirect_uri'],
        'code_verifier': code_verifier,
    }
    headers = {'Accept': 'application/json'}
    methods = disc.get('token_endpoint_auth_methods_supported', ['client_secret_basic'])
    if 'client_secret_post' in methods:
        form['client_id'] = cfg['client_id']
        form['client_secret'] = cfg['client_secret']
    else:
        credentials = (
            f'{urllib.parse.quote(cfg["client_id"], safe="")}:{urllib.parse.quote(cfg["client_secret"], safe="")}'
        )
        headers['Authorization'] = 'Basic ' + base64.b64encode(credentials.encode('utf-8')).decode('ascii')
    try:
        tokens = _http_json(
            urllib.request.Request(
                disc['token_endpoint'],
                data=urllib.parse.urlencode(form).encode('utf-8'),
                headers=headers,
                method='POST',
            )
        )
        claims = _http_json(
            urllib.request.Request(
                disc['userinfo_endpoint'],
                headers={'Authorization': 'Bearer ' + tokens['access_token'], 'Accept': 'application/json'},
            )
        )
        if tokens.get('id_token'):
            check_id_token(tokens['id_token'], cfg, claims)
        return claims
    except (urllib.error.HTTPError, KeyError) as error:
        raise InvalidOidcAuth from error


def login_from_claims(claims):
    """Login du compte : claim `auth.oidc.login_claim`, sans repli sur une autre (jamais l'e-mail).

    Paramètres :
        claims : informations renvoyées par userinfo.

    Retourne :
        le login, ou chaîne vide s'il est absent.
    """
    login = claims.get(settings()['login_claim']) or ''
    return login.strip() if isinstance(login, str) else ''
