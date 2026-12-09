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
    """Liste des termes du thésaurus, triés par position.

    Paramètres (requête) :
        reference : ne garder que cette catégorie (facultatif).

    Retourne :
        {'items': termes}.
    """
    query = select(Thesaurus).order_by(Thesaurus.position, Thesaurus.label, Thesaurus.id)
    if 'reference' in request.args:
        query = query.where(Thesaurus.reference == request.args['reference'])
    return {'items': ThesaurusSchema(many=True).dump(g.db.scalars(query))}


@bp.post('/thesaurus')
def create_tag():
    """Crée une catégorie ou un terme (droit de modifier le thésaurus requis).

    Corps JSON : reference, label, code.

    Retourne :
        le terme créé, code 201.
    """
    require_thesaurus_editor()
    item = svc.create_tag(payload(ThesaurusSchema()))
    g.db.commit()
    return ThesaurusSchema().dump(item), 201


@bp.put('/thesaurus/<int:key>')
def update_tag(key):
    """Renomme un terme et son pictogramme (droit de modifier le thésaurus requis).

    Paramètres :
        key : identifiant du terme (dans l'URL).

    Corps JSON : label.

    Retourne :
        le terme mis à jour.
    """
    require_thesaurus_editor()
    item = svc.get(Thesaurus, key)
    svc.rename_tag(item, payload(ThesaurusSchema(only=('label',)))['label'])
    g.db.commit()
    return ThesaurusSchema().dump(item)


@bp.put('/thesaurus/<int:key>/move')
def move_tag(key):
    """Décale un terme d'une place parmi ses voisins (droit de modifier le thésaurus requis).

    Paramètres :
        key : identifiant du terme (dans l'URL).

    Corps JSON : direction (`up` ou `down`).

    Retourne :
        {'items': termes du groupe dans le nouvel ordre}.
    """
    require_thesaurus_editor()
    item = svc.get(Thesaurus, key)
    direction = lenient_payload(TagMoveSchema())['direction']
    siblings = svc.move_tag(item, direction)
    g.db.commit()
    return {'items': ThesaurusSchema(many=True).dump(siblings)}


@bp.delete('/thesaurus/<int:key>')
def remove_tag(key):
    """Supprime un terme (droit de modifier le thésaurus requis).

    Paramètres :
        key : identifiant du terme (dans l'URL).

    Retourne :
        une réponse vide, code 204.
    """
    require_thesaurus_editor()
    svc.delete_tag(svc.get(Thesaurus, key))
    g.db.commit()
    return '', 204


@bp.get('/thesaurus/<int:key>/pictogram')
def pictogram(key):
    """Pictogramme PNG d'un terme.

    Paramètres :
        key : identifiant du terme (dans l'URL).

    Retourne :
        l'image PNG ; erreur 404 si le terme n'a pas de pictogramme.
    """
    path = files.pictogram_path(svc.get(Thesaurus, key))
    return send_file(path, mimetype='image/png', download_name='pictogramme.png', max_age=0)


@bp.put('/thesaurus/<int:key>/pictogram')
def put_pictogram(key):
    """Remplace le pictogramme d'un terme (droit de modifier le thésaurus requis).

    Paramètres :
        key : identifiant du terme (dans l'URL).

    Corps multipart : `file`, image PNG.

    Retourne :
        une réponse vide, code 204.
    """
    require_thesaurus_editor()
    item = svc.get(Thesaurus, key)
    file = request.files.get('file')
    if not file:
        raise ValidationError({'file': ['Fichier PNG requis.']})
    files.store_pictogram(item, file)
    return '', 204


@bp.delete('/thesaurus/<int:key>/pictogram')
def delete_pictogram(key):
    """Supprime le pictogramme d'un terme (droit de modifier le thésaurus requis).

    Paramètres :
        key : identifiant du terme (dans l'URL).

    Retourne :
        une réponse vide, code 204.
    """
    require_thesaurus_editor()
    files.pictogram_path(svc.get(Thesaurus, key)).unlink()
    return '', 204
