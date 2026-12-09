"""Bannières de la page d’accueil."""

import random

from flask import Blueprint, abort, jsonify, request, send_file
from marshmallow import ValidationError

from .. import banners
from ..auth import require_admin
from ..schemas import BannerPositionSchema
from .params import lenient_payload

bp = Blueprint('banners', __name__)


def banner_image(name):
    """Envoie l'image d'une bannière.

    Paramètres :
        name : nom du fichier de la bannière.

    Retourne :
        la réponse fichier (sans cache) ; erreur 404 si la bannière n'existe pas.
    """
    path = banners.path_of(name)
    if not path:
        abort(404, description='Bannière introuvable.')
    response = send_file(path, mimetype=banners.mime(name), download_name='banniere')
    response.headers['Cache-Control'] = 'no-cache'
    return response


@bp.get('/banners/random')
def random_banner():
    """Bannière de la page d'accueil tirée au hasard, avec sa hauteur de cadrage.

    Retourne :
        {'name', 'position'} ; erreur 404 s'il n'y a aucune bannière.
    """
    names = banners.names()
    if not names:
        abort(404, description='Aucune bannière.')
    name = random.choice(names)
    return jsonify({'name': name, 'position': banners.position(name)})


@bp.get('/banners')
def list_banners():
    """Liste les bannières avec leur cadrage (administrateurs uniquement).

    Retourne :
        {'items': [{name, position}]}.
    """
    require_admin()
    return {'items': banners.listing()}


@bp.post('/banners')
def add_banner():
    """Ajoute une bannière (administrateurs uniquement).

    Corps multipart : `file`, image JPEG, PNG ou WebP.

    Retourne :
        {'name', 'position': 50}, code 201 ; erreur 422 si le fichier n'est pas une image acceptable.
    """
    require_admin()
    file = request.files.get('file')
    name = banners.store(file) if file else None
    if not name:
        raise ValidationError({'file': ['Image JPEG, PNG ou WebP requise.']})
    return {'name': name, 'position': 50}, 201


@bp.get('/banners/<name>/image')
def banner_file(name):
    """Image d'une bannière.

    Paramètres :
        name : nom de la bannière (dans l'URL).

    Retourne :
        l'image (voir `banner_image`).
    """
    return banner_image(name)


@bp.put('/banners/<name>')
def update_banner(name):
    """Modifie la hauteur de cadrage d'une bannière (administrateurs uniquement).

    Paramètres :
        name : nom de la bannière (dans l'URL).

    Corps JSON : position (0 à 100).

    Retourne :
        {'name', 'position'}.
    """
    require_admin()
    if not banners.path_of(name):
        abort(404, description='Bannière introuvable.')
    value = lenient_payload(BannerPositionSchema())['position']
    banners.set_position(name, value)
    return {'name': name, 'position': value}


@bp.delete('/banners/<name>')
def delete_banner(name):
    """Supprime une bannière (administrateurs uniquement).

    Paramètres :
        name : nom de la bannière (dans l'URL).

    Retourne :
        une réponse vide, code 204.
    """
    require_admin()
    if not banners.path_of(name):
        abort(404, description='Bannière introuvable.')
    banners.remove(name)
    return '', 204
