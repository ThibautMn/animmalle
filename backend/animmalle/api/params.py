"""Aides de lecture des requêtes partagées par les routes (corps, pagination, tri, filtres, envoi de fichier)."""
from datetime import date
import json

from flask import abort, g, request, current_app
from marshmallow import ValidationError
from sqlalchemy import select, func

from ..models import EvenementUsage
from .. import files
from .. import search as finder


def track(kind, resource=None, key=None):
    """Enregistre un événement d'usage ; un échec ne doit jamais bloquer la requête."""
    try:
        g.db.add(EvenementUsage(type=kind, ressource=resource, ressource_id=None if key is None else str(key)))
        g.db.commit()
    except Exception:  # noqa: BLE001
        g.db.rollback()
        current_app.logger.warning('Événement d’usage non enregistré.', exc_info=True)


def payload(schema):
    return schema.load(request.get_json())


def integer_arg(name, default, minimum=1, maximum=1000000):
    value = request.args.get(name, str(default))
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValidationError({name: ['Entier requis.']}) from None
    if not minimum <= number <= maximum:
        raise ValidationError({name: ['Valeur hors limites.']})
    return number


def sort_args():
    """Tri demandé par `tri` (nom|date) et `ordre` (asc|desc) ; None sans tri explicite."""
    mode = request.args.get('tri')
    if mode is None:
        return None
    if mode not in ('nom', 'date'):
        raise ValidationError({'tri': ['Valeur hors limites.']})
    direction = request.args.get('ordre', 'desc' if mode == 'date' else 'asc')
    if direction not in ('asc', 'desc'):
        raise ValidationError({'ordre': ['Valeur hors limites.']})
    return mode, direction == 'desc'


def apply_sort(query, model, name_column):
    """Remplace l'ordre de la requête selon `tri`/`ordre` (date = date de dernière modification)."""
    choice = sort_args()
    if choice is None:
        return query
    mode, descending = choice
    column = model.date_modif if mode == 'date' else name_column
    column = column.desc().nulls_last() if descending else column.asc().nulls_last()
    return query.order_by(None).order_by(column, name_column, model.id)


def id_args(name):
    result = []
    for value in request.args.getlist(name):
        try:
            key = int(value)
            if key < 1:
                raise ValueError
        except ValueError:
            raise ValidationError({name: ['Identifiant entier positif requis.']}) from None
        result.append(key)
    return set(result)


def paginate(items, dump=None):
    """Page demandée de `items` ; `dump` ne sérialise que les éléments de cette page."""
    page = integer_arg('page', 1)
    size = integer_arg('page_size', 50, maximum=200)
    chunk = items[(page - 1) * size:page * size]
    return {'items': [dump(item) for item in chunk] if dump else chunk, 'total': len(items), 'page': page,
            'page_size': size}


def count_rows(query):
    return g.db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))


def search_terms():
    """Chaque mot de chaque paramètre q est un critère (ET) : renvoie (motif LIKE, motif d'extension) échappés."""
    for word in finder.split_terms(request.args.getlist('q')):
        pattern = finder.like_pattern(word)
        yield pattern, f'%.{pattern[1:-1]}'


def like(column, pattern):
    return finder.folded(column).like(pattern, escape='\\')


def multipart_data(schema):
    """Corps JSON, ou multipart avec le champ `data` (JSON) et un fichier optionnel `file`."""
    if request.mimetype == 'multipart/form-data':
        try:
            data = json.loads(request.form.get('data', ''))
        except ValueError:
            raise ValidationError({'data': ['Objet JSON requis.']}) from None
        return schema.load(data)
    return payload(schema)


def upload_file(item):
    file = request.files.get('file')
    if not file:
        abort(422, description='Champ multipart file requis.')
    item.url = files.store_upload(file)
    item.date_modif = date.today()
    g.db.commit()
    return item
