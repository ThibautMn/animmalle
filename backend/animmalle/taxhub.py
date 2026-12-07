"""Client minimal de l'API TaxHub du PNC : recherche Taxref, médias d'un taxon, import d'un média."""

import io
import json
import unicodedata
from pathlib import PurePosixPath
from urllib.error import URLError
from urllib.parse import quote, unquote, urlencode, urlsplit
from urllib.request import Request, urlopen

from flask import abort, current_app

TIMEOUT = 15
MIN_SEARCH_CHARS = 3  # longueur minimale d'une saisie pour interroger TaxHub


def enabled():
    return bool(current_app.extensions['settings']['taxhub']['api_url'])


def api_url():
    """Adresse de TaxHub (déjà normalisée par la configuration) ; 503 si TaxHub n'est pas configuré."""
    if not enabled():
        abort(503, description='TaxHub n’est pas configuré.')
    return current_app.extensions['settings']['taxhub']['api_url']


def _get(url, limit):
    request = Request(url, headers={'Accept': '*/*', 'User-Agent': 'animmalle'})
    try:
        with urlopen(request, timeout=TIMEOUT) as response:
            content = response.read(limit + 1)
    except (URLError, OSError, ValueError):
        abort(502, description='TaxHub est indisponible.')
    if len(content) > limit:
        abort(422, description='Fichier trop volumineux.')
    return content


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
        and urlsplit(row.get('media_url') or row.get('url') or '').scheme in ('http', 'https')
    ]


class Download:
    """Fichier téléchargé, compatible avec files.store_upload."""

    def __init__(self, filename, content):
        self.filename = filename
        self.stream = io.BytesIO(content)


def download_media(cd_ref, id_media, limit):
    """Télécharge un média déjà publié par TaxHub pour ce taxon ; aucune URL libre n'est acceptée."""
    media = next((item for item in media_list(cd_ref) if item['id_media'] == id_media), None)
    if media is None:
        abort(404, description='Média TaxHub introuvable.')
    parts = urlsplit(media['url'])
    name = PurePosixPath(unquote(parts.path)).name
    # Espaces ou accents du chemin source : réencodage avant la requête.
    url = parts._replace(path=quote(unquote(parts.path))).geturl()
    return media, Download(name, _get(url, limit))
