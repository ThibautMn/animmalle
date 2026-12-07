"""Outils communs aux services : lecture, références du thésaurus, relations, date de modification."""

from datetime import date

from flask import abort, g
from marshmallow import ValidationError
from sqlalchemy import delete

from ..models import Thesaurus


def get(model, key):
    item = g.db.get(model, key)
    if item is None:
        abort(404, description='Élément introuvable.')
    return item


def touch(item):
    """Date de dernière modification : aujourd'hui."""
    item.date_modif = date.today()


def apply_fields(model, data, item=None, **defaults):
    """Crée l'élément s'il est absent (`defaults` sert au constructeur), copie les champs, date et `flush`."""
    if item is None:
        item = model(**defaults)
        g.db.add(item)
    for key, value in data.items():
        setattr(item, key, value)
    touch(item)
    g.db.flush()
    return item


def reference(key, family=None):
    if key is None:
        return
    item = g.db.get(Thesaurus, key)
    if item is None or (family and item.reference not in family):
        raise ValidationError({'references': [f'Référence {key} absente ou de catégorie incorrecte.']})


def replace_links(model, owner_column, owner_id, target_column, ids):
    g.db.execute(delete(model).where(getattr(model, owner_column) == owner_id))
    for key in dict.fromkeys(ids):
        g.db.add(model(**{owner_column: owner_id, target_column: key}))
