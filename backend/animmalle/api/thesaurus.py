"""Thésaurus et pictogrammes."""

from flask import Blueprint, g, request, send_file
from marshmallow import ValidationError
from sqlalchemy import select

from .. import files
from .. import services as svc
from ..auth import require_thesaurus_editor
from ..models import Thesaurus
from ..schemas import TagMoveSchema, ThesaurusSchema
from .params import lenient_payload, payload

bp = Blueprint('thesaurus', __name__)


@bp.get('/thesaurus')
def thesaurus():
    query = select(Thesaurus).order_by(Thesaurus.position, Thesaurus.label, Thesaurus.id)
    if 'reference' in request.args:
        query = query.where(Thesaurus.reference == request.args['reference'])
    return {'items': ThesaurusSchema(many=True).dump(g.db.scalars(query))}


@bp.post('/thesaurus')
def create_tag():
    require_thesaurus_editor()
    item = svc.create_tag(payload(ThesaurusSchema()))
    g.db.commit()
    return ThesaurusSchema().dump(item), 201


@bp.put('/thesaurus/<int:key>')
def update_tag(key):
    require_thesaurus_editor()
    item = svc.get(Thesaurus, key)
    svc.rename_tag(item, payload(ThesaurusSchema(only=('label',)))['label'])
    g.db.commit()
    return ThesaurusSchema().dump(item)


@bp.put('/thesaurus/<int:key>/move')
def move_tag(key):
    require_thesaurus_editor()
    item = svc.get(Thesaurus, key)
    direction = lenient_payload(TagMoveSchema())['direction']
    siblings = svc.move_tag(item, direction)
    g.db.commit()
    return {'items': ThesaurusSchema(many=True).dump(siblings)}


@bp.delete('/thesaurus/<int:key>')
def remove_tag(key):
    require_thesaurus_editor()
    svc.delete_tag(svc.get(Thesaurus, key))
    g.db.commit()
    return '', 204


@bp.get('/thesaurus/<int:key>/pictogram')
def pictogram(key):
    path = files.pictogram_path(svc.get(Thesaurus, key))
    return send_file(path, mimetype='image/png', download_name='pictogramme.png', max_age=0)


@bp.put('/thesaurus/<int:key>/pictogram')
def put_pictogram(key):
    require_thesaurus_editor()
    item = svc.get(Thesaurus, key)
    file = request.files.get('file')
    if not file:
        raise ValidationError({'file': ['Fichier PNG requis.']})
    files.store_pictogram(item, file)
    return '', 204


@bp.delete('/thesaurus/<int:key>/pictogram')
def delete_pictogram(key):
    require_thesaurus_editor()
    files.pictogram_path(svc.get(Thesaurus, key)).unlink()
    return '', 204
