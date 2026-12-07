"""Thésaurus et pictogrammes."""
import re
import unicodedata

from flask import Blueprint, abort, g, request, send_file
from marshmallow import ValidationError
from sqlalchemy import select, func
from werkzeug.exceptions import HTTPException

from ..auth import require_thesaurus_editor
from ..constants import REF_TYPE_OUTIL
from ..models import Thesaurus
from ..schemas import ThesaurusSchema
from .. import services as svc
from .. import files
from .params import payload

bp = Blueprint('thesaurus', __name__)


@bp.get('/thesaurus')
def thesaurus():
    query = select(Thesaurus).order_by(Thesaurus.position, Thesaurus.label, Thesaurus.id)
    if 'reference' in request.args:
        query = query.where(Thesaurus.reference == request.args['reference'])
    return {'items': ThesaurusSchema(many=True).dump(g.db.scalars(query))}


def tool_type_code(label):
    """Code libre tiré du libellé : il nomme la page `/pages/<code>` du type d'outil."""
    plain = unicodedata.normalize('NFKD', label).encode('ascii', 'ignore').decode().lower()
    base = re.sub(r'[^a-z0-9]+', '_', plain).strip('_')[:70] or 'type_outil'
    used = set(g.db.scalars(select(Thesaurus.code)))
    code, number = base, 1
    while code in used:
        number += 1
        code = f'{base}_{number}'
    return code


@bp.post('/thesaurus')
def create_tag():
    require_thesaurus_editor()
    data = payload(ThesaurusSchema())
    if data['reference']:
        if not g.db.scalar(select(Thesaurus.id).where(Thesaurus.reference == '', Thesaurus.code == data['reference'])):
            raise ValidationError({'reference': ['Catégorie introuvable.']})
    elif not data['code']:
        raise ValidationError({'code': ['Code requis pour une catégorie.']})
    if data['reference'] == REF_TYPE_OUTIL and not data['code']:
        data['code'] = tool_type_code(data['label'])
    last = g.db.scalar(select(func.max(Thesaurus.position)).where(Thesaurus.reference == data['reference']))
    item = Thesaurus(**data, position=0 if last is None else last + 1)
    g.db.add(item)
    g.db.commit()
    return ThesaurusSchema().dump(item), 201


def label_shared(item):
    # Le pictogramme est nommé d'après le libellé : un autre terme homonyme l'utilise peut-être.
    return bool(g.db.scalar(select(Thesaurus.id).where(Thesaurus.label == item.label, Thesaurus.id != item.id)))


@bp.put('/thesaurus/<int:key>')
def update_tag(key):
    require_thesaurus_editor()
    item = svc.get(Thesaurus, key)
    data = payload(ThesaurusSchema(only=('label',)))
    old_label, shared = item.label, label_shared(item)
    item.label = data['label']
    g.db.flush()  # contraintes vérifiées (libellé déjà pris : 409) avant de toucher au fichier
    files.rename_pictogram(item, old_label, shared=shared)
    g.db.commit()
    return ThesaurusSchema().dump(item)


@bp.put('/thesaurus/<int:key>/move')
def move_tag(key):
    require_thesaurus_editor()
    item = svc.get(Thesaurus, key)
    direction = (request.get_json(silent=True) or {}).get('direction')
    if direction not in ('up', 'down'):
        raise ValidationError({'direction': ['Valeur attendue : up ou down.']})
    siblings = list(g.db.scalars(select(Thesaurus).where(Thesaurus.reference == item.reference).order_by(Thesaurus.position, Thesaurus.label, Thesaurus.id)))
    index = siblings.index(item)
    target = index - 1 if direction == 'up' else index + 1
    if 0 <= target < len(siblings):
        siblings[index], siblings[target] = siblings[target], siblings[index]
    for number, sibling in enumerate(siblings):
        sibling.position = number
    g.db.commit()
    return {'items': ThesaurusSchema(many=True).dump(siblings)}


@bp.delete('/thesaurus/<int:key>')
def remove_tag(key):
    require_thesaurus_editor()
    item = svc.get(Thesaurus, key)
    if item.reference == '' and g.db.scalar(select(Thesaurus.id).where(Thesaurus.reference == item.code)):
        abort(409, description='Catégorie encore utilisée.')
    shared = label_shared(item)
    g.db.delete(item)
    g.db.flush()  # terme encore référencé : 409 avant de supprimer le pictogramme
    if not shared:
        try:
            files.pictogram_path(item).unlink(missing_ok=True)
        except (OSError, HTTPException):
            pass
    g.db.commit()
    return '', 204


@bp.get('/thesaurus/<int:key>/pictogram')
def pictogram(key):
    return send_file(files.pictogram_path(svc.get(Thesaurus, key)), mimetype='image/png', max_age=0)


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
