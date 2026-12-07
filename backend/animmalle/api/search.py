"""Recherche générale."""
from flask import Blueprint, g, request
from marshmallow import ValidationError
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from ..models import Animation, RelAnimTag, Sequence
from .. import services as svc
from .. import search as finder
from .animations import animation_query
from .media import filtered_media, media_query, media_value
from .outils import filtered_outils, outil_query
from .params import count_rows, integer_arg, paginate

bp = Blueprint('search', __name__)


SEARCH_KINDS = ('animations', 'outils', 'media')


def animation_fields(item, start=''):
    """Contenus consultables d'une animation, avec leur provenance, pour les extraits de recherche.

    `start` : début de la description, déjà affiché et donc exclu des extraits.
    """
    fields = [('Description', finder.after_start(item.description, start)), ('Objectifs', item.objectifs),
              ('Avant l’animation', item.pre_anim), ('Après l’animation', item.post_anim),
              ('Lieu', item.lieu), ('Public spécifique', item.public_specifique), ('Auteurs', item.auteurs)]
    for seq in item.sequences:
        label = f'Séquence « {seq.titre} »'
        fields += [(label, seq.titre), (f'{label} · Déroulement', seq.description),
                   (f'{label} · Objectifs', seq.objectifs), (f'{label} · Matériel complémentaire', seq.materiel_div)]
        for tool in seq.outils:
            label = f'Outil facilitateur « {tool.nom} »'
            fields += [(label, tool.nom), (f'{label} · Description', tool.description),
                       (f'{label} · Variante', tool.variante), (f'{label} · Matériel', tool.materiel)]
        for medium in seq.materiel:
            label = f'Média « {medium.nom} »'
            fields += [(label, medium.nom), (f'{label} · Description', medium.description)]
    return fields


def search_animations(terms):
    query, _ = animation_query(deep=True)
    page = integer_arg('page', 1)
    size = integer_arg('page_size', 20, maximum=100)
    total = g.db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    keys = [row[0].id for row in g.db.execute(query.offset((page - 1) * size).limit(size))]
    loaded = {}
    if keys:
        full = (select(Animation).where(Animation.id.in_(keys))
                .options(selectinload(Animation.sequences).selectinload(Sequence.materiel),
                         selectinload(Animation.sequences).selectinload(Sequence.outils)))
        loaded = {item.id: item for item in g.db.scalars(full)}
    tags_by_anim = {key: [] for key in keys}
    if keys:
        for anim_id, tag_id in g.db.execute(select(RelAnimTag.fk_anim_id, RelAnimTag.fk_thes_id)
                                            .where(RelAnimTag.fk_anim_id.in_(keys)).order_by(RelAnimTag.id)):
            tags_by_anim[anim_id].append(tag_id)
    items = []
    for key in keys:
        item = loaded[key]
        start = finder.first_lines(item.description)
        items.append({'id': item.id, 'titre': item.titre, 'statut': item.statut, 'auteurs': item.auteurs,
                      'tags': tags_by_anim[key], 'fk_duree_id': item.fk_duree_id, 'debut': start,
                      'extraits': finder.build_snippets(animation_fields(item, start), terms)})
    return {'items': items, 'total': total, 'page': page, 'page_size': size}


def search_listed(items, dump, fields, terms, start=False):
    """Pagine une liste déjà filtrée, sérialise la page (`dump`) et y joint les extraits.

    `fields(item)` donne les (source, contenu) d'un élément sérialisé.
    """
    result = paginate(items, dump)
    for item in result['items']:
        if start:  # `debut` : premières lignes de la description, toujours affichées
            item['debut'] = finder.first_lines(item['description'])
        item['extraits'] = finder.build_snippets(fields(item), terms)
    return result


@bp.get('/search')
def general_search():
    """Recherche générale (ET entre les mots) dans la pédathèque, les outils facilitateurs et la médiathèque.

    `kind` choisit l'onglet détaillé et ses filtres (mêmes paramètres que /animations, /outils et /media) ;
    `counts` donne le nombre de résultats de chaque onglet pour la seule recherche texte.
    """
    terms = finder.split_terms(request.args.getlist('q'))
    kind = request.args.get('kind', 'animations')
    if kind not in SEARCH_KINDS:
        raise ValidationError({'kind': ['Valeur hors limites.']})
    if not terms:
        return {'terms': [], 'kind': kind, 'items': [], 'total': 0, 'page': 1, 'page_size': 20,
                'counts': dict.fromkeys(SEARCH_KINDS, 0)}
    # Compteurs en SQL : aucun élément n'est chargé ni sérialisé pour les onglets non affichés.
    counts = {'animations': count_rows(animation_query(deep=True, filtered=False)[0]),
              'outils': count_rows(outil_query(filtered=False)), 'media': count_rows(media_query(filtered=False))}
    if kind == 'animations':
        result = search_animations(terms)
    elif kind == 'outils':
        result = search_listed(filtered_outils(), svc.outil_dict, lambda item: [
            ('Description', finder.after_start(item['description'], item['debut'])),
            ('Variante', item['variante']), ('Matériel', item['materiel'])], terms, start=True)
    else:
        result = search_listed(filtered_media(), media_value, lambda item: [('Description', item['description'])], terms)
    return {**result, 'terms': terms, 'kind': kind, 'counts': counts}
