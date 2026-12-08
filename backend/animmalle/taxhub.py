"""Client minimal de l'API TaxHub du PNC : recherche Taxref, médias d'un taxon, import d'un média."""

import io
import ipaddress
import json
import re
import socket
import time
import unicodedata
import urllib.request
from pathlib import PurePosixPath
from urllib.error import URLError
from urllib.parse import quote, unquote, urlencode, urlsplit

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
    return bool(current_app.extensions['settings']['taxhub']['api_url'])


def api_url():
    """Adresse de TaxHub (déjà normalisée par la configuration) ; 503 si TaxHub n'est pas configuré."""
    if not enabled():
        abort(503, description='TaxHub n’est pas configuré.')
    return current_app.extensions['settings']['taxhub']['api_url']


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Une redirection contournerait la liste blanche d'hôtes et le contrôle des adresses : refusée."""

    def redirect_request(self, *args, **kwargs):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def _read(url, limit, media=False):
    request = urllib.request.Request(url, headers={'Accept': '*/*', 'User-Agent': 'animmalle'})
    try:
        with _opener.open(request, timeout=TIMEOUT) as response:
            kind = response.headers.get_content_type() if media else ''
            content = response.read(limit + 1)
    except (URLError, OSError, ValueError):
        abort(502, description='TaxHub est indisponible.')
    if len(content) > limit:
        abort(422, description='Fichier trop volumineux.')
    if media and not kind.startswith(MEDIA_TYPES):
        abort(422, description='Le fichier TaxHub n’est pas un média accepté.')
    return (content, kind) if media else content


def _get(url, limit):
    """Réponse de l'API TaxHub (adresse de la configuration), sans suivre de redirection."""
    return _read(url, limit)


def _addresses(host):
    """Adresses IP du nom d'hôte (surchargé par les tests)."""
    try:
        return {info[4][0] for info in socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)}
    except OSError:
        return set()


def _media_hosts():
    """Hôtes autorisés pour les médias : celui de `taxhub.api_url` et `taxhub.media_hosts`."""
    cfg = current_app.extensions['settings']['taxhub']
    return {urlsplit(cfg['api_url']).hostname, *cfg.get('media_hosts', [])}


def _media_url_allowed(url):
    parts = urlsplit(url)
    return parts.scheme in ('http', 'https') and not parts.username and parts.hostname in _media_hosts()


def _fetch_media(url, limit):
    """Télécharge un média : hôte de la liste blanche, adresses publiques (sauf `allow_private_network`).

    Renvoie `(contenu, type MIME annoncé)`."""
    if not _media_url_allowed(url):
        abort(422, description='Adresse de média non autorisée.')
    if not current_app.extensions['settings']['taxhub']['allow_private_network']:
        addresses = _addresses(urlsplit(url).hostname)
        if not addresses or not all(ipaddress.ip_address(item.split('%')[0]).is_global for item in addresses):
            abort(422, description='Adresse de média non autorisée.')
    return _read(url, limit, media=True)


def _json(path, params=None):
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
    """
    return unicodedata.normalize('NFD', text).encode('ascii', 'ignore').decode().casefold()


def _matches(item, term):
    """Saisie présente dans un nom vernaculaire ou scientifique ; écarte les taxons trouvés par le seul auteur."""
    return term in _plain(item.get('nom_vern') or '') or term in _plain(item.get('lb_nom') or '')


def _sort_key(item, term=''):
    """Classement : nom vernaculaire commençant par la saisie, puis le contenant, puis les autres noms
    vernaculaires, enfin les taxons sans nom vernaculaire (ceux dont le nom scientifique commence par la saisie
    d'abord). Dans chaque groupe : ordre alphabétique du premier nom vernaculaire, sans casse ni accents."""
    term = _plain(term.strip())
    names = [_plain(name.strip()) for name in (item.get('nom_vern') or '').split(',') if name.strip()]
    latin = _plain(item.get('lb_nom') or '')
    if names:
        group = 0 if any(name.startswith(term) for name in names) else 1 if any(term in name for name in names) else 2
    else:
        group = 3 if latin.startswith(term) else 4
    return (group, names[0] if names else '', latin)


def search_taxa(term):
    """Résultats mis en cache quelques minutes (par processus) ; les recherches distinctes sont limitées par compte."""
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
    return candidates[:MAX_RESULTS]


def taxon(cd_ref):
    row = _json(f'taxref/{int(cd_ref)}')
    if not isinstance(row, dict):
        abort(502, description='Réponse TaxHub invalide.')
    return {
        key: row.get(key) for key in ('cd_nom', 'cd_ref', 'lb_nom', 'nom_valide', 'nom_vern', 'regne', 'group2_inpn')
    }


def media_list(cd_ref):
    rows = _json(f'tmedias/bycdref/{int(cd_ref)}')
    if not isinstance(rows, list):
        abort(502, description='Réponse TaxHub invalide.')
    return [
        {
            'id_media': row['id_media'],
            'titre': row.get('titre') or '',
            'auteur': row.get('auteur') or '',
            'source': row.get('source') or '',
            'licence': row.get('licence') or '',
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
        self.filename = filename
        self.stream = io.BytesIO(content)


def _fetch_listed(cd_ref, id_media, limit):
    """Média publié par TaxHub pour ce taxon : `(fiche, nom de fichier, contenu, type MIME)`. Aucune URL libre
    n'est acceptée (hôte de la liste blanche, pas de redirection, type de contenu vérifié)."""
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
    """Télécharge un média TaxHub pour l'importer."""
    media, name, content, _ = _fetch_listed(cd_ref, id_media, limit)
    return media, Download(name, content)


# Types d'aperçu servis au navigateur : pas de SVG ni de HTML (script dans l'origine de l'API).
PREVIEW_TYPES = re.compile(r'image/(png|jpeg|gif|webp)|audio/[\w.+-]+|video/[\w.+-]+|application/pdf')


def preview_media(cd_ref, id_media, limit):
    """Contenu d'aperçu d'un média TaxHub, relayé par l'API : `(contenu, type MIME)`."""
    _, _, content, kind = _fetch_listed(cd_ref, id_media, limit)
    if not PREVIEW_TYPES.fullmatch(kind):
        abort(422, description='Aperçu indisponible pour ce format.')
    return content, kind
