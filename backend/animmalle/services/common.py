"""Outils communs aux services : lecture, références du thésaurus, relations, date de modification."""

from datetime import date

from flask import abort, g
from marshmallow import ValidationError
from sqlalchemy import delete

from ..models import Thesaurus


def get(model, key):
    """Lit un élément par clé primaire.

    Paramètres :
        model : classe du modèle.
        key : valeur de la clé primaire.

    Retourne :
        l'élément ; erreur 404 s'il n'existe pas.
    """
    item = g.db.get(model, key)
    if item is None:
        abort(404, description='Élément introuvable.')
    return item


def touch(item):
    """Date de dernière modification : aujourd'hui.

    Paramètres :
        item : élément portant `date_modif`.

    Retourne :
        rien.
    """
    item.date_modif = date.today()


def apply_fields(model, data, item=None, **defaults):
    """Crée l'élément s'il est absent, copie les champs, met à jour la date et `flush`.

    Paramètres :
        model : classe du modèle.
        data : champs à copier sur l'élément.
        item : élément existant, ou None pour en créer un.
        **defaults : arguments du constructeur à la création.

    Retourne :
        l'élément enregistré.
    """
    if item is None:
        item = model(**defaults)
        g.db.add(item)
    for key, value in data.items():
        setattr(item, key, value)
    touch(item)
    g.db.flush()
    return item


def reference(key, family=None):
    """Vérifie qu'un terme du thésaurus existe et appartient à l'une des catégories attendues.

    Paramètres :
        key : identifiant du terme (None = rien à vérifier).
        family : catégories (`reference`) acceptées ; None = toutes.

    Retourne :
        rien.

    Lève :
        ValidationError si le terme est absent ou de mauvaise catégorie.
    """
    if key is None:
        return
    item = g.db.get(Thesaurus, key)
    if item is None or (family and item.reference not in family):
        raise ValidationError({'references': [f'Référence {key} absente ou de catégorie incorrecte.']})


def replace_links(model, owner_column, owner_id, target_column, ids):
    """Remplace toutes les relations d'un élément par la liste donnée (doublons ignorés).

    Paramètres :
        model : table de relation.
        owner_column : colonne désignant l'élément propriétaire.
        owner_id : identifiant du propriétaire.
        target_column : colonne désignant la cible.
        ids : identifiants des cibles à relier.

    Retourne :
        rien.
    """
    g.db.execute(delete(model).where(getattr(model, owner_column) == owner_id))
    for key in dict.fromkeys(ids):
        g.db.add(model(**{owner_column: owner_id, target_column: key}))
