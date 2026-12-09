"""Client minimal de l'API TaxHub du PNC : recherche Taxref, médias d'un taxon, import d'un média."""

import html
import io
import ipaddress
import json
import re
import socket
import time
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlencode, urljoin, urlsplit

from flask import abort, current_app

from . import ratelimit

TIMEOUT = 15
SEARCH_CACHE_SECONDS = 300
SEARCH_CACHE_SIZE = 200
# Types de contenu acceptés pour un média importé (TaxHub : images, sons, vidéos, documents PDF).
MEDIA_TYPES = ('image/', 'video/', 'audio/', 'application/pdf')
_search_cache = {}  # (processus) saisie normalisée -> (échéance, résultats)
MIN_SEARCH_CHARS = 3  # longueur minimale d'une saisie pour interroger TaxHub


def enabled():
    """Indique si TaxHub est configuré.

    Retourne :
        True si `taxhub.api_url` est renseignée.
    """
    return bool(current_app.extensions['settings']['taxhub']['api_url'])


def api_url():
    """Adresse de TaxHub (déjà normalisée par la configuration).

    Retourne :
        l'adresse ; erreur 503 si TaxHub n'est pas configuré.
    """
    if not enabled():
        abort(503, description='TaxHub n’est pas configuré.')
    return current_app.extensions['settings']['taxhub']['api_url']


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Une redirection contournerait la liste blanche d'hôtes et le contrôle des adresses : refusée."""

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
# Redirections suivies au plus pour un média (Wikimedia : Special:FilePath puis Special:Redirect puis upload).
MAX_REDIRECTS = 5


class _Redirect(Exception):
    """Redirection d'un média : `location` est la nouvelle adresse, à revalider avant de la suivre."""

    def __init__(self, location):
        """Mémorise l'adresse cible.

        Paramètres :
            location : adresse absolue vers laquelle le serveur redirige.

        Retourne :
            rien.
        """
        super().__init__(location)
        self.location = location


def _read(url, limit, media=False):
    """Lit une adresse HTTP avec limite de taille (sans redirection) et, pour un média, contrôle du type de contenu.

    Paramètres :
        url : adresse à lire.
        limit : taille maximale acceptée, en octets.
        media : si vrai, vérifie le type MIME et le renvoie avec le contenu.

    Retourne :
        le contenu (octets), ou le couple (contenu, type MIME) pour un média ; erreurs 502 ou 422 sinon.
    """
    agent = current_app.extensions['settings']['taxhub']['user_agent']
    request = urllib.request.Request(url, headers={'Accept': '*/*', 'User-Agent': agent})
    try:
        with _opener.open(request, timeout=TIMEOUT) as response:
            kind = response.headers.get_content_type() if media else ''
            content = response.read(limit + 1)
    except HTTPError as error:
        location = error.headers.get('Location') if error.headers else None
        if media and error.code in (301, 302, 303, 307, 308) and location:
            raise _Redirect(urljoin(url, location)) from error
        abort(502, description='TaxHub est indisponible.')
    except (URLError, OSError, ValueError):
        abort(502, description='TaxHub est indisponible.')
    if len(content) > limit:
        abort(422, description='Fichier trop volumineux.')
    if media and kind == 'application/ogg':
        # Wikimedia sert ses sons .ogg sous ce type générique ; le navigateur les lit comme de l'audio.
        kind = 'audio/ogg'
    if media and not kind.startswith(MEDIA_TYPES):
        abort(422, description='Le fichier TaxHub n’est pas un média accepté.')
    return (content, kind) if media else content


def _get(url, limit):
    """Réponse de l'API TaxHub (adresse de la configuration), sans suivre de redirection.

    Paramètres :
        url : adresse de l'API.
        limit : taille maximale acceptée, en octets.

    Retourne :
        le contenu (octets).
    """
    return _read(url, limit)


def _addresses(host):
    """Adresses IP du nom d'hôte (surchargé par les tests).

    Paramètres :
        host : nom d'hôte.

    Retourne :
        l'ensemble des adresses (vide si la résolution échoue).
    """
    try:
        return {info[4][0] for info in socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)}
    except OSError:
        return set()


def _media_hosts():
    """Hôtes autorisés pour les médias : celui de `taxhub.api_url` et `taxhub.media_hosts`.

    Retourne :
        l'ensemble des noms d'hôtes.
    """
    cfg = current_app.extensions['settings']['taxhub']
    return {urlsplit(cfg['api_url']).hostname, *cfg.get('media_hosts', [])}


def _media_url_allowed(url):
    """Indique si l'adresse d'un média est autorisée (http(s), sans identifiants, hôte de la liste blanche).

    Paramètres :
        url : adresse du média.

    Retourne :
        True si l'adresse est acceptable.
    """
    parts = urlsplit(url)
    return parts.scheme in ('http', 'https') and not parts.username and parts.hostname in _media_hosts()


def _fetch_media(url, limit):
    """Télécharge un média : hôte de la liste blanche, adresses publiques (sauf `allow_private_network`). Les
    redirections (au plus `MAX_REDIRECTS`) sont suivies à la main, chaque destination subissant les mêmes contrôles.

    Paramètres :
        url : adresse du média.
        limit : taille maximale acceptée, en octets.

    Retourne :
        le couple (contenu, type MIME annoncé) ; erreur 422 si une adresse n'est pas autorisée ou si les redirections
        sont trop nombreuses.
    """
    for _ in range(MAX_REDIRECTS + 1):
        if not _media_url_allowed(url):
            abort(422, description='Adresse de média non autorisée.')
        if not current_app.extensions['settings']['taxhub']['allow_private_network']:
            addresses = _addresses(urlsplit(url).hostname)
            if not addresses or not all(ipaddress.ip_address(item.split('%')[0]).is_global for item in addresses):
                abort(422, description='Adresse de média non autorisée.')
        try:
            return _read(url, limit, media=True)
        except _Redirect as redirect:
            url = redirect.location
    abort(422, description='Trop de redirections pour ce média.')


def _json(path, params=None):
    """Interroge l'API TaxHub et décode la réponse JSON.

    Paramètres :
        path : chemin relatif de la ressource.
        params : paramètres de requête (facultatifs).

    Retourne :
        le document JSON ; erreur 502 si la réponse est invalide.
    """
    url = f'{api_url()}/{path}' + (f'?{urlencode(params)}' if params else '')
    try:
        return json.loads(_get(url, 10 * 1024 * 1024))
    except ValueError:
        abort(502, description='Réponse TaxHub invalide.')


# Liste Taxref du parc national (id_list) : TaxHub ne renvoie, avec have_media=true, que les taxons ayant au moins
# un média. TaxHub cherche aussi dans les noms d'auteurs et ne trie pas par pertinence : tous ses résultats sont
# demandés, sans quoi un taxon peut être coupé (« blai » : le blaireau n'est que le 176e résultat).
ID_LIST_PNC = 50003
MAX_CANDIDATES = 20000
MAX_RESULTS = 50


def _plain(text):
    """Comparaison et tri des noms : sans accents ni casse.

    Distinct de `search.fold` (conserve la longueur du texte pour positionner les extraits) : ici les lettres sans
    décomposition ASCII (œ, æ…) sont supprimées et `casefold` développe ß, ce qui ne conviendrait pas aux extraits.

    Paramètres :
        text : texte à normaliser.

    Retourne :
        le texte en ASCII minuscule.
    """
    return unicodedata.normalize('NFD', text).encode('ascii', 'ignore').decode().casefold()


def _matches(item, term):
    """Saisie présente dans un nom vernaculaire ou scientifique ; écarte les taxons trouvés par le seul auteur.

    Paramètres :
        item : taxon renvoyé par TaxHub.
        term : saisie normalisée par `_plain`.

    Retourne :
        True si la saisie figure dans l'un des noms.
    """
    return term in _plain(item.get('nom_vern') or '') or term in _plain(item.get('lb_nom') or '')


def _sort_key(item, term=''):
    """Clé de classement : nom vernaculaire commençant par la saisie, puis le contenant, puis les autres noms
    vernaculaires, enfin les taxons sans nom vernaculaire (ceux dont le nom scientifique commence par la saisie
    d'abord). Dans chaque groupe : ordre alphabétique du premier nom vernaculaire, sans casse ni accents.

    Paramètres :
        item : taxon renvoyé par TaxHub.
        term : saisie de l'utilisateur.

    Retourne :
        un tuple (groupe, premier nom vernaculaire, nom scientifique) pour `sort`.
    """
    term = _plain(term.strip())
    names = [_plain(name.strip()) for name in (item.get('nom_vern') or '').split(',') if name.strip()]
    latin = _plain(item.get('lb_nom') or '')
    if names:
        group = 0 if any(name.startswith(term) for name in names) else 1 if any(term in name for name in names) else 2
    else:
        group = 3 if latin.startswith(term) else 4
    return (group, names[0] if names else '', latin)


def search_taxa(term):
    """Recherche de taxons, résultats mis en cache quelques minutes (par processus) ; les recherches distinctes sont
    limitées par compte.

    Paramètres :
        term : saisie de l'utilisateur.

    Retourne :
        la liste (50 au plus) de taxons {cd_ref, lb_nom, nom_vern, nom_valide, group2_inpn}.
    """
    key = _plain(term.strip())
    cached = _search_cache.get(key)
    if cached and cached[0] > time.monotonic():
        return cached[1]
    ratelimit.throttle_heavy()
    items = _search(term)
    if len(_search_cache) >= SEARCH_CACHE_SIZE:
        _search_cache.clear()
    _search_cache[key] = (time.monotonic() + SEARCH_CACHE_SECONDS, items)
    return items


def _search(term):
    """Interroge TaxHub, écarte les taxons trouvés par le seul auteur, déduplique par `cd_ref` et classe.

    Paramètres :
        term : saisie de l'utilisateur.

    Retourne :
        la liste (50 au plus) de taxons ; erreur 502 si la réponse est invalide.
    """
    rows = _json(
        'taxref/allnamebylist',
        {'id_list': ID_LIST_PNC, 'have_media': 'true', 'search_name': term, 'limit': MAX_CANDIDATES},
    )
    if not isinstance(rows, list):
        abort(502, description='Réponse TaxHub invalide.')
    plain = _plain(term.strip())
    candidates = [
        {key: row.get(key) for key in ('cd_ref', 'lb_nom', 'nom_vern', 'nom_valide', 'group2_inpn')}
        for row in rows[:MAX_CANDIDATES]
        if isinstance(row, dict) and type(row.get('cd_ref')) is int
    ]
    # Écarte les taxons trouvés par le seul nom d'auteur.
    candidates = [item for item in candidates if _matches(item, plain)]
    # Les synonymes partagent le cd_ref de leur taxon de référence : une seule entrée par cd_ref.
    seen = set()
    candidates = [item for item in candidates if item['cd_ref'] not in seen and not seen.add(item['cd_ref'])]
    candidates.sort(key=lambda item: _sort_key(item, term))
    return _with_media(candidates[:MAX_RESULTS])


def _with_media(items):
    """Ne garde que les taxons ayant au moins un média importable : TaxHub compte aussi les médias dont l'hôte n'est
    pas autorisé (`taxhub.media_hosts`), qui n'apparaîtraient pas dans la médiathèque. Une erreur transitoire de
    TaxHub ne masque pas le taxon.

    Paramètres :
        items : taxons à vérifier.

    Retourne :
        les taxons conservés, dans le même ordre.
    """
    app = current_app._get_current_object()

    def has_media(item):
        with app.app_context():
            try:
                return bool(media_list(item['cd_ref']))
            except Exception:
                return True

    with ThreadPoolExecutor(max_workers=8) as pool:
        keep = list(pool.map(has_media, items))
    return [item for item, ok in zip(items, keep, strict=True) if ok]


def taxon(cd_ref):
    """Fiche d'un taxon.

    Paramètres :
        cd_ref : code de référence Taxref.

    Retourne :
        un dictionnaire {cd_nom, cd_ref, lb_nom, nom_valide, nom_vern, regne, group2_inpn} ; erreur 502 si la
        réponse est invalide.
    """
    row = _json(f'taxref/{int(cd_ref)}')
    if not isinstance(row, dict):
        abort(502, description='Réponse TaxHub invalide.')
    return {
        key: row.get(key) for key in ('cd_nom', 'cd_ref', 'lb_nom', 'nom_valide', 'nom_vern', 'regne', 'group2_inpn')
    }


def _text(value):
    """Texte brut d'un champ TaxHub : Wikimedia renseigne parfois l'auteur avec du HTML (lien « <a …>Nom</a> »).

    Paramètres :
        value : valeur du champ.

    Retourne :
        le texte sans balises, entités décodées et espaces normalisés (chaîne vide si absent).
    """
    return ' '.join(html.unescape(re.sub(r'<[^>]*>', '', str(value or ''))).split())


def media_list(cd_ref):
    """Médias publiés par TaxHub pour un taxon, limités aux adresses autorisées.

    Paramètres :
        cd_ref : code de référence Taxref.

    Retourne :
        une liste de {id_media, titre, auteur, source, licence, id_type, url}.
    """
    rows = _json(f'tmedias/bycdref/{int(cd_ref)}')
    if not isinstance(rows, list):
        abort(502, description='Réponse TaxHub invalide.')
    return [
        {
            'id_media': row['id_media'],
            'titre': _text(row.get('titre')),
            'auteur': _text(row.get('auteur')),
            'source': _text(row.get('source')),
            'licence': _text(row.get('licence')),
            'id_type': row.get('id_type'),
            'url': row.get('media_url') or row.get('url') or '',
        }
        for row in rows
        if isinstance(row, dict)
        and type(row.get('id_media')) is int
        and _media_url_allowed(row.get('media_url') or row.get('url') or '')
    ]


class Download:
    """Fichier téléchargé, compatible avec files.store_upload."""

    def __init__(self, filename, content):
        """Encapsule un contenu téléchargé.

        Paramètres :
            filename : nom du fichier.
            content : contenu (octets).

        Retourne :
            rien.
        """
        self.filename = filename
        self.stream = io.BytesIO(content)


def _fetch_listed(cd_ref, id_media, limit):
    """Télécharge un média publié par TaxHub pour ce taxon. Aucune URL libre n'est acceptée (hôte de la liste
    blanche, pas de redirection, type de contenu vérifié).

    Paramètres :
        cd_ref : code de référence Taxref.
        id_media : identifiant du média chez TaxHub.
        limit : taille maximale acceptée, en octets.

    Retourne :
        le tuple (fiche du média, nom de fichier, contenu, type MIME) ; erreur 404 si le média n'est pas listé.
    """
    media = next((item for item in media_list(cd_ref) if item['id_media'] == id_media), None)
    if media is None:
        abort(404, description='Média TaxHub introuvable.')
    ratelimit.throttle_heavy()
    parts = urlsplit(media['url'])
    name = PurePosixPath(unquote(parts.path)).name
    # Espaces ou accents du chemin source : réencodage avant la requête.
    url = parts._replace(path=quote(unquote(parts.path))).geturl()
    content, kind = _fetch_media(url, limit)
    return media, name, content, kind


def download_media(cd_ref, id_media, limit):
    """Télécharge un média TaxHub pour l'importer.

    Paramètres :
        cd_ref : code de référence Taxref.
        id_media : identifiant du média chez TaxHub.
        limit : taille maximale acceptée, en octets.

    Retourne :
        le couple (fiche du média, `Download` compatible avec `files.store_upload`).
    """
    media, name, content, _ = _fetch_listed(cd_ref, id_media, limit)
    return media, Download(name, content)


# Types d'aperçu servis au navigateur : pas de SVG ni de HTML (script dans l'origine de l'API).
PREVIEW_TYPES = re.compile(r'image/(png|jpeg|gif|webp)|audio/[\w.+-]+|video/[\w.+-]+|application/pdf')


def preview_media(cd_ref, id_media, limit):
    """Contenu d'aperçu d'un média TaxHub, relayé par l'API.

    Paramètres :
        cd_ref : code de référence Taxref.
        id_media : identifiant du média chez TaxHub.
        limit : taille maximale acceptée, en octets.

    Retourne :
        le couple (contenu, type MIME) ; erreur 422 si le format n'est pas prévisualisable.
    """
    _, _, content, kind = _fetch_listed(cd_ref, id_media, limit)
    if not PREVIEW_TYPES.fullmatch(kind):
        abort(422, description='Aperçu indisponible pour ce format.')
    return content, kind
