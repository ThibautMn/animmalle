"""Bannières de la page d’accueil."""
import random

from flask import Blueprint, abort, jsonify, request, send_file
from marshmallow import ValidationError

from ..auth import require_admin
from .. import banners

bp = Blueprint('banners', __name__)


def banner_image(name):
    path = banners.path_of(name)
    if not path:
        abort(404, description='Bannière introuvable.')
    response = send_file(path, mimetype=banners.mime(name))
    response.headers['Cache-Control'] = 'no-cache'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


@bp.get('/banners/random')
def random_banner():
    """Bannière de la page d'accueil tirée au hasard, avec sa hauteur de cadrage."""
    names = banners.names()
    if not names:
        abort(404, description='Aucune bannière.')
    name = random.choice(names)
    response = jsonify({'name': name, 'position': banners.position(name)})
    response.headers['Cache-Control'] = 'no-store'
    return response


@bp.get('/banners')
def list_banners():
    require_admin()
    return {'items': banners.listing()}


@bp.post('/banners')
def add_banner():
    require_admin()
    file = request.files.get('file')
    name = banners.store(file) if file else None
    if not name:
        raise ValidationError({'file': ['Image JPEG, PNG ou WebP requise.']})
    return {'name': name, 'position': 50}, 201


@bp.get('/banners/<name>/image')
def banner_file(name):
    return banner_image(name)


@bp.put('/banners/<name>')
def update_banner(name):
    require_admin()
    value = (request.get_json(silent=True) or {}).get('position')
    if not banners.path_of(name):
        abort(404, description='Bannière introuvable.')
    if type(value) is not int or not 0 <= value <= 100:
        raise ValidationError({'position': ['Entier entre 0 et 100 requis.']})
    banners.set_position(name, value)
    return {'name': name, 'position': value}


@bp.delete('/banners/<name>')
def delete_banner(name):
    require_admin()
    if not banners.path_of(name):
        abort(404, description='Bannière introuvable.')
    banners.remove(name)
    return '', 204
