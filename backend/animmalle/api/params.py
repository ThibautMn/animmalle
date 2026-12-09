"""Aides de lecture des requêtes partagées par les routes (corps, pagination, tri, filtres, envoi de fichier)."""

import json
from dataclasses import dataclass

from flask import abort, current_app, g, request
from marshmallow import ValidationError
from sqlalchemy import func, or_, select

from .. import services as svc
from ..constants import Statut
from ..models import EvenementUsage


@dataclass
class TaggedQuery:
    """Requête de liste et identifiants des tags demandés (pertinence) ; la 2e colonne des lignes est `matched`."""

    query: object
    tags: object


def track(kind, resource=None, key=None):
    """Enregistre un événement d'usage ; un échec ne doit jamais bloquer la requête.

    Paramètres :
        kind : type d'événement (connexion, consultation, téléchargement).
        resource : type de ressource concernée, ou None.
        key : identifiant de la ressource, ou None.

    Retourne :
        rien.
    """
    try:
        g.db.add(EvenementUsage(type=kind, ressource=resource, ressource_id=None if key is None else str(key)))
        g.db.commit()
    except Exception:  # noqa: BLE001
        g.db.rollback()
        current_app.logger.warning('Événement d’usage non enregistré.', exc_info=True)


def payload(schema):
    """Lit et valide le corps JSON de la requête.

    Paramètres :
        schema : schéma Marshmallow de validation.

    Retourne :
        les données validées ; une `ValidationError` devient une réponse 422.
    """
    return schema.load(request.get_json())


def lenient_payload(schema):
    """Corps JSON absent, illisible ou non objet : traité comme `{}` (les champs manquants sont alors signalés).

    Paramètres :
        schema : schéma Marshmallow de validation.

    Retourne :
        les données validées.
    """
    data = request.get_json(silent=True)
    return schema.load(data if isinstance(data, dict) else {})


def integer_arg(name, default, minimum=1, maximum=1000000):
    """Paramètre de requête entier borné.

    Paramètres :
        name : nom du paramètre.
        default : valeur par défaut si le paramètre est absent.
        minimum : borne minimale incluse.
        maximum : borne maximale incluse.

    Retourne :
        l'entier ; `ValidationError` si la valeur n'est pas un entier ou sort des bornes.
    """
    value = request.args.get(name, str(default))
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValidationError({name: ['Entier requis.']}) from None
    if not minimum <= number <= maximum:
        raise ValidationError({name: ['Valeur hors limites.']})
    return number


def sort_args():
    """Tri demandé par `tri` (nom|date) et `ordre` (asc|desc).

    Retourne :
        le couple (mode, décroissant), ou None sans tri explicite ; `ValidationError` si une valeur est invalide.
    """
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
    """Remplace l'ordre de la requête selon `tri`/`ordre` (date = date de dernière modification).

    Paramètres :
        query : requête SQLAlchemy.
        model : modèle de la table triée.
        name_column : colonne du nom, utilisée pour le tri par nom et en second critère.

    Retourne :
        la requête, réordonnée si un tri est demandé.
    """
    choice = sort_args()
    if choice is None:
        return query
    mode, descending = choice
    column = model.date_modif if mode == 'date' else name_column
    column = column.desc().nulls_last() if descending else column.asc().nulls_last()
    return query.order_by(None).order_by(column, name_column, model.id)


def id_args(name):
    """Identifiants entiers positifs d'un paramètre de requête répété.

    Paramètres :
        name : nom du paramètre.

    Retourne :
        l'ensemble des identifiants ; `ValidationError` si une valeur est invalide.
    """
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


def page_args(default_size, max_size):
    """Page et taille de page demandées (`page`, `page_size`).

    Paramètres :
        default_size : taille de page par défaut.
        max_size : taille de page maximale.

    Retourne :
        le couple (page, taille).
    """
    return integer_arg('page', 1), integer_arg('page_size', default_size, maximum=max_size)


def count_rows(query):
    """Nombre de lignes d'une requête, sans tenir compte de son ordre.

    Paramètres :
        query : requête SQLAlchemy.

    Retourne :
        le nombre de lignes.
    """
    return g.db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))


def paginate_query(query, dump, default_size=50, max_size=200):
    """Page demandée d'une requête SQL.

    Paramètres :
        query : requête SQLAlchemy.
        dump : fonction qui sérialise chaque ligne de la page.
        default_size : taille de page par défaut.
        max_size : taille de page maximale.

    Retourne :
        {'items', 'total', 'page', 'page_size'}.
    """
    page, size = page_args(default_size, max_size)
    rows = g.db.execute(query.offset((page - 1) * size).limit(size)).all()
    return {'items': [dump(row) for row in rows], 'total': count_rows(query), 'page': page, 'page_size': size}


def filter_reference(query, column, include_arg, exclude_arg, filtered=True):
    """Filtre « inclus / exclus » d'une colonne de référence ; l'exclusion conserve les lignes où elle est NULL.

    Paramètres :
        query : requête SQLAlchemy.
        column : colonne de référence filtrée.
        include_arg : paramètre de requête des valeurs à inclure.
        exclude_arg : paramètre de requête des valeurs à exclure.
        filtered : si faux, la requête est rendue telle quelle.

    Retourne :
        la requête filtrée.
    """
    if not filtered:
        return query
    included = id_args(include_arg)
    if included:
        query = query.where(column.in_(included))
    excluded = id_args(exclude_arg)
    if excluded:
        query = query.where(or_(column.is_(None), column.not_in(excluded)))
    return query


def statut_args(name):
    """Statuts du paramètre `name` (`statut` ou `non_statut`) ; ensemble vide si absent.

    Une valeur non entière donne « Entier requis. », un entier qui n'est pas un statut « Valeur hors limites. ».

    Paramètres :
        name : nom du paramètre.

    Retourne :
        l'ensemble des statuts demandés.
    """
    try:
        values = {int(value) for value in request.args.getlist(name)}
    except ValueError:
        raise ValidationError({name: ['Entier requis.']}) from None
    if not values <= set(Statut):
        raise ValidationError({name: ['Valeur hors limites.']})
    return values


def neighbors(rows, key, brief=lambda row: row[0]):
    """Voisins de `key` dans `rows`.

    Paramètres :
        rows : tuples dont le premier élément est l'identifiant, dans l'ordre d'affichage.
        key : identifiant recherché.
        brief : fonction qui met en forme un voisin (identifiant nu par défaut).

    Retourne :
        {'found', 'position', 'total', 'previous', 'next'}.
    """
    position = next((index for index, row in enumerate(rows) if row[0] == key), None)
    if position is None:
        return {'found': False, 'previous': None, 'next': None, 'position': None, 'total': len(rows)}
    return {
        'found': True,
        'position': position + 1,
        'total': len(rows),
        'previous': brief(rows[position - 1]) if position > 0 else None,
        'next': brief(rows[position + 1]) if position + 1 < len(rows) else None,
    }


def multipart_data(schema):
    """Corps JSON, ou multipart avec le champ `data` (JSON) et un fichier optionnel `file`.

    Paramètres :
        schema : schéma Marshmallow de validation.

    Retourne :
        les données validées ; `ValidationError` si `data` n'est pas un objet JSON.
    """
    if request.mimetype == 'multipart/form-data':
        try:
            data = json.loads(request.form.get('data', ''))
        except ValueError:
            raise ValidationError({'data': ['Objet JSON requis.']}) from None
        return schema.load(data)
    return payload(schema)


def upload_file(item):
    """Enregistre le fichier multipart `file` d'un média ou d'un outil.

    Paramètres :
        item : média ou outil à compléter.

    Retourne :
        l'élément mis à jour ; erreur 422 si le champ `file` est absent.
    """
    file = request.files.get('file')
    if not file:
        abort(422, description='Champ multipart file requis.')
    svc.attach_file(item, file)
    g.db.commit()
    return item
