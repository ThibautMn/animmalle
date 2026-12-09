"""Envoi des fichiers d’une fiche (aperçu, vignette, original, kit ZIP), commun aux médias et aux outils."""

from flask import request, send_file

from .. import files, kit, ratelimit
from ..constants import EVENT_TELECHARGEMENT
from .params import track


def send_preview(item):
    """Aperçu navigable du fichier (PDF ou original) ; les conversions sont mises en cache sur le serveur seulement.

    Paramètres :
        item : média ou outil dont on prévisualise le fichier ; le paramètre de requête `natif=1` demande l'original.

    Retourne :
        la réponse fichier.
    """
    ratelimit.throttle_heavy()
    source, mime = files.preview_file(item, native=request.args.get('natif') == '1')
    return send_file(source, mimetype=mime, download_name='apercu.pdf' if mime == 'application/pdf' else 'apercu')


def send_thumbnail(item):
    """Vignette JPEG ; le cache privé explicite est le seul à échapper à `no-store` (voir `headers.py`).

    Paramètres :
        item : média ou outil.

    Retourne :
        la réponse fichier, avec un cache privé d'un jour.
    """
    response = send_file(files.thumbnail_file(item), mimetype='image/jpeg', download_name='vignette.jpg')
    response.headers['Cache-Control'] = 'private, max-age=86400'
    return response


def send_original(item, resource=None):
    """Fichier d'origine en téléchargement.

    Paramètres :
        item : média ou outil.
        resource : type de ressource dont le téléchargement est suivi (None = pas de suivi).

    Retourne :
        la réponse fichier, en pièce jointe.
    """
    source = files.media_path(item)
    if resource:
        track(EVENT_TELECHARGEMENT, resource, item.id)
    return send_file(source, as_attachment=True, download_name=source.name)


def send_kit(item, fiche, name, fallback, resource=None, **options):
    """Kit ZIP de la fiche.

    Paramètres :
        item : fiche concernée.
        fiche : contenu de la fiche à exporter.
        name : nom souhaité pour le fichier.
        fallback : nom de repli si `name` est inutilisable.
        resource : type de ressource dont le téléchargement est suivi (None = pas de suivi).
        **options : options transmises à `kit.export_kit` (ex. formats).

    Retourne :
        la réponse fichier ZIP, en pièce jointe.
    """
    ratelimit.throttle_heavy()
    archive = kit.export_kit(fiche, **options)
    if resource:
        track(EVENT_TELECHARGEMENT, resource, item.id)
    return send_file(
        archive, mimetype='application/zip', as_attachment=True, download_name=kit.safe_name(name, fallback) + '.zip'
    )
