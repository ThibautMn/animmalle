"""Client minimal de l'API TaxHub du PNC : recherche Taxref, médias d'un taxon, import d'un média."""

import io
import json
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import PurePosixPath
from urllib.error import URLError
from urllib.parse import quote, unquote, urlencode, urlsplit
from urllib.request import Request, urlopen

from flask import abort, current_app, g
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from .models import TaxonMedia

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


# Taxons dont TaxHub publie au moins un média. La liste complète des médias TaxHub (/tmedias/, quelques Mo) est
# relue une fois par jour ; les taxons déjà enregistrés en base (table taxon_media) restent proposés même si
# leur média disparaît. Si cette liste est indisponible, seuls les premiers candidats sont vérifiés un par un.
# `_NO_MEDIA` : taxons sans média (cd_ref -> instant du constat), valables _CACHE_SECONDS. Dictionnaire de module
# par processus, simplement vidé au-delà de 5 000 entrées : suffisant, sans éviction plus fine.
_NO_MEDIA = {}
_CACHE_SECONDS = 600
_ILLUSTRATED_SECONDS = 24 * 3600
_ILLUSTRATED = {'refs': None, 'at': 0.0}
_ILLUSTRATED_LOCK = threading.Lock()
# TaxHub cherche aussi dans les noms d'auteurs et ne trie pas par pertinence : tous ses résultats sont demandés,
# sans quoi un taxon illustré peut être coupé (« blai » : le blaireau n'est que le 176e résultat).
MAX_CANDIDATES = 20000
MAX_CHECKED = 100
MAX_RESULTS = 50


def _illustrated(base):
    """cd_ref ayant au moins un média selon TaxHub ; dernière liste connue, ou None, si TaxHub ne répond pas."""
    with _ILLUSTRATED_LOCK:
        if _ILLUSTRATED['refs'] is not None and time.monotonic() - _ILLUSTRATED['at'] < _ILLUSTRATED_SECONDS:
            return _ILLUSTRATED['refs']
        try:
            rows = json.loads(_get(f'{base}/tmedias/', 100 * 1024 * 1024))
            if not isinstance(rows, list):
                raise ValueError
        except Exception:
            # Nouvel essai à la prochaine recherche ; la liste périmée reste plus utile qu'aucune.
            return _ILLUSTRATED['refs']
        _ILLUSTRATED['refs'] = frozenset(
            row['cd_ref'] for row in rows if isinstance(row, dict) and type(row.get('cd_ref')) is int
        )
        _ILLUSTRATED['at'] = time.monotonic()
        return _ILLUSTRATED['refs']


def _known(cd_refs):
    """cd_ref déjà enregistrés ; base indisponible ou table absente : aucun (TaxHub est alors interrogé)."""
    try:
        return set(g.db.scalars(select(TaxonMedia.cd_ref).where(TaxonMedia.cd_ref.in_(cd_refs))))
    except SQLAlchemyError:
        g.db.rollback()
        return set()


def _remember(taxa):
    """Enregistre les nouveaux taxons illustrés ; l'enregistrement n'est qu'un accélérateur et n'échoue jamais."""
    for item in taxa:
        try:
            with g.db.begin_nested():
                g.db.add(
                    TaxonMedia(
                        cd_ref=item['cd_ref'],
                        lb_nom=(item['lb_nom'] or '')[:250],
                        nom_vern=item['nom_vern'],
                        nom_valide=item['nom_valide'],
                        group2_inpn=(item['group2_inpn'] or None) and item['group2_inpn'][:100],
                    )
                )
            g.db.commit()
        except SQLAlchemyError:
            # Déjà enregistré par une requête concurrente, ou table absente.
            g.db.rollback()


def _has_media(base, cd_ref, known):
    """Vrai/faux selon TaxHub, None si TaxHub ne répond pas ; les taxons connus ne sont pas réinterrogés."""
    if cd_ref in known:
        return True
    failed = _NO_MEDIA.get(cd_ref)
    if failed and time.monotonic() - failed < _CACHE_SECONDS:
        return False
    try:
        rows = json.loads(_get(f'{base}/tmedias/bycdref/{cd_ref}', 10 * 1024 * 1024))
    except Exception:
        return None
    if isinstance(rows, list) and rows:
        return True
    if len(_NO_MEDIA) > 5000:
        _NO_MEDIA.clear()
    _NO_MEDIA[cd_ref] = time.monotonic()
    return False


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
    rows = _json('taxref/allnamebylist', {'search_name': term, 'limit': MAX_CANDIDATES})
    if not isinstance(rows, list):
        abort(502, description='Réponse TaxHub invalide.')
    plain = _plain(term.strip())
    candidates = [
        {key: row.get(key) for key in ('cd_ref', 'lb_nom', 'nom_vern', 'nom_valide', 'group2_inpn')}
        for row in rows[:MAX_CANDIDATES]
        if isinstance(row, dict) and type(row.get('cd_ref')) is int
    ]
    candidates = [item for item in candidates if _matches(item, plain)]
    # Les synonymes partagent le cd_ref de leur taxon de référence : une seule entrée par cd_ref.
    seen = set()
    candidates = [item for item in candidates if item['cd_ref'] not in seen and not seen.add(item['cd_ref'])]
    # Seuls les taxons ayant au moins un média sont proposés.
    base = api_url()
    known = _known([item['cd_ref'] for item in candidates])
    illustrated = _illustrated(base)
    if illustrated is not None:
        result = [item for item in candidates if item['cd_ref'] in known or item['cd_ref'] in illustrated]
        confirmed = illustrated
    else:
        # Repli : vérification un par un des premiers candidats ; un échec ponctuel ne masque pas le taxon.
        candidates.sort(key=lambda item: _sort_key(item, term))
        candidates = candidates[:MAX_CHECKED]
        with ThreadPoolExecutor(max_workers=20) as pool:
            flags = list(pool.map(lambda item: _has_media(base, item['cd_ref'], known), candidates))
        result = [item for item, flag in zip(candidates, flags, strict=False) if flag is not False]
        confirmed = {item['cd_ref'] for item, flag in zip(candidates, flags, strict=False) if flag}
    result.sort(key=lambda item: _sort_key(item, term))
    result = result[:MAX_RESULTS]
    _remember([item for item in result if item['cd_ref'] in confirmed and item['cd_ref'] not in known])
    return result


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
