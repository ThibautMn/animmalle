"""Thésaurus : catégories et termes, positions et pictogramme partagé."""

import re
import unicodedata

from flask import abort, g
from marshmallow import ValidationError
from sqlalchemy import func, select
from werkzeug.exceptions import HTTPException

from .. import files
from ..constants import REF_TYPE_OUTIL
from ..models import Thesaurus


def tool_type_code(label):
    """Code libre tiré du libellé : il nomme la page `/pages/<code>` du type d'outil.

    Paramètres :
        label : libellé du type d'outil.

    Retourne :
        un code en minuscules ASCII, unique parmi les codes existants (suffixe numérique si besoin).
    """
    plain = unicodedata.normalize('NFKD', label).encode('ascii', 'ignore').decode().lower()
    base = re.sub(r'[^a-z0-9]+', '_', plain).strip('_')[:70] or 'type_outil'
    used = set(g.db.scalars(select(Thesaurus.code)))
    code, number = base, 1
    while code in used:
        number += 1
        code = f'{base}_{number}'
    return code


def create_tag(data):
    """Crée une catégorie (sans `reference`) ou un terme, placé en dernière position de son groupe.

    Paramètres :
        data : données validées (`reference`, `label`, `code`).

    Retourne :
        l'élément créé (sans commit).
    """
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
    return item


def label_shared(item):
    """Indique si un autre terme porte le même libellé (le pictogramme est nommé d'après le libellé).

    Paramètres :
        item : terme du thésaurus.

    Retourne :
        True si un homonyme existe.
    """
    return bool(g.db.scalar(select(Thesaurus.id).where(Thesaurus.label == item.label, Thesaurus.id != item.id)))


def rename_tag(item, label):
    """Renomme le terme puis son pictogramme ; le fichier n'est touché qu'après la vérification des contraintes.

    Paramètres :
        item : terme à renommer.
        label : nouveau libellé.

    Retourne :
        rien.
    """
    old_label, shared = item.label, label_shared(item)
    item.label = label
    g.db.flush()  # libellé déjà pris : 409 avant de toucher au fichier
    files.rename_pictogram(item, old_label, shared=shared)


def move_tag(item, direction):
    """Décale le terme d'une place parmi ses voisins et renumérote le groupe.

    Paramètres :
        item : terme à déplacer.
        direction : `up` (vers le haut) ou `down` (vers le bas).

    Retourne :
        la liste des termes du groupe dans le nouvel ordre.
    """
    siblings = list(
        g.db.scalars(
            select(Thesaurus)
            .where(Thesaurus.reference == item.reference)
            .order_by(Thesaurus.position, Thesaurus.label, Thesaurus.id)
        )
    )
    index = siblings.index(item)
    target = index - 1 if direction == 'up' else index + 1
    if 0 <= target < len(siblings):
        siblings[index], siblings[target] = siblings[target], siblings[index]
    for number, sibling in enumerate(siblings):
        sibling.position = number
    return siblings


def delete_tag(item):
    """Supprime le terme, puis son pictogramme s'il n'est pas partagé.

    Paramètres :
        item : terme ou catégorie à supprimer.

    Retourne :
        rien ; erreur 409 si une catégorie est encore utilisée ou si le terme est référencé.
    """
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
