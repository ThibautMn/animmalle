"""Recherche générale."""

from flask import Blueprint, g, request
from marshmallow import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from .. import search as finder
from .. import services as svc
from ..models import Animation, Media, Sequence
from .animations import animation_query, tags_by_animation
from .media import media_query, media_value
from .outils import outil_query
from .params import count_rows, page_args, paginate_query

bp = Blueprint('search', __name__)


SEARCH_KINDS = ('animations', 'outils', 'media')


def animation_fields(item, start=''):
    """Contenus consultables d'une animation, avec leur provenance, pour les extraits de recherche.

    Paramètres :
        item : animation (séquences, outils et médias chargés).
        start : début de la description, déjà affiché et donc exclu des extraits.

    Retourne :
        une liste de couples (source, contenu).
    """
    fields = [
        ('Description', finder.after_start(item.description, start)),
        ('Objectifs', item.objectifs),
        ('Avant l’animation', item.pre_anim),
        ('Après l’animation', item.post_anim),
        ('Lieu', item.lieu),
        ('Public spécifique', item.public_specifique),
        ('Auteurs', item.auteurs),
    ]
    for seq in item.sequences:
        label = f'Séquence « {seq.titre} »'
        fields += [
            (label, seq.titre),
            (f'{label} · Déroulement', seq.description),
            (f'{label} · Objectifs', seq.objectifs),
            (f'{label} · Matériel complémentaire', seq.materiel_div),
        ]
        for tool in seq.outils:
            label = f'Outil facilitateur « {tool.nom} »'
            fields += [
                (label, tool.nom),
                (f'{label} · Description', tool.description),
                (f'{label} · Variante', tool.variante),
                (f'{label} · Matériel', tool.materiel),
            ]
        for medium in seq.materiel:
            label = f'Média « {medium.nom} »'
            fields += [(label, medium.nom), (f'{label} · Description', medium.description)]
    return fields


def search_animations(terms):
    """Page de résultats de la recherche générale pour les animations, avec extraits.

    Paramètres :
        terms : mots recherchés.

    Retourne :
        {'items', 'total', 'page', 'page_size'}.
    """
    query = animation_query(deep=True).query
    page, size = page_args(20, 100)
    total = count_rows(query)
    keys = [row[0].id for row in g.db.execute(query.offset((page - 1) * size).limit(size))]
    loaded = {}
    if keys:
        full = (
            select(Animation)
            .where(Animation.id.in_(keys))
            .options(
                selectinload(Animation.sequences).selectinload(Sequence.materiel),
                selectinload(Animation.sequences).selectinload(Sequence.outils),
            )
        )
        loaded = {item.id: item for item in g.db.scalars(full)}
    tags_by_anim = tags_by_animation(keys)
    items = []
    for key in keys:
        item = loaded[key]
        start = finder.first_lines(item.description)
        items.append(
            {
                'id': item.id,
                'titre': item.titre,
                'statut': item.statut,
                'auteurs': item.auteurs,
                'tags': tags_by_anim[key],
                'fk_duree_id': item.fk_duree_id,
                'debut': start,
                'extraits': finder.build_snippets(animation_fields(item, start), terms),
            }
        )
    return {'items': items, 'total': total, 'page': page, 'page_size': size}


def search_listed(query, dump, fields, terms, start=False):
    """Pagine une requête déjà filtrée, sérialise la page et y joint les extraits.

    Paramètres :
        query : requête SQLAlchemy filtrée.
        dump : fonction qui sérialise une ligne.
        fields : fonction qui donne les couples (source, contenu) d'un élément sérialisé.
        terms : mots recherchés.
        start : si vrai, ajoute `debut` (premières lignes de la description).

    Retourne :
        {'items', 'total', 'page', 'page_size'}, chaque élément portant ses `extraits`.
    """
    result = paginate_query(query, dump)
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

    Paramètres (requête) :
        q : mots recherchés (répétable).
        kind : `animations`, `outils` ou `media`.

    Retourne :
        {'items', 'total', 'page', 'page_size', 'terms', 'kind', 'counts'}.
    """
    terms = finder.split_terms(request.args.getlist('q'))
    kind = request.args.get('kind', 'animations')
    if kind not in SEARCH_KINDS:
        raise ValidationError({'kind': ['Valeur hors limites.']})
    if not terms:
        return {
            'terms': [],
            'kind': kind,
            'items': [],
            'total': 0,
            'page': 1,
            'page_size': 20,
            'counts': dict.fromkeys(SEARCH_KINDS, 0),
        }
    # Compteurs en SQL : aucun élément n'est chargé ni sérialisé pour les onglets non affichés.
    counts = {
        'animations': count_rows(animation_query(deep=True, filtered=False).query),
        'outils': count_rows(outil_query(filtered=False)),
        'media': count_rows(media_query(filtered=False).query),
    }
    if kind == 'animations':
        result = search_animations(terms)
    elif kind == 'outils':
        result = search_listed(
            outil_query(),
            lambda row: svc.outil_dict(row[0]),
            lambda item: [
                ('Description', finder.after_start(item['description'], item['debut'])),
                ('Variante', item['variante']),
                ('Matériel', item['materiel']),
            ],
            terms,
            start=True,
        )
    else:
        media = media_query()
        result = search_listed(
            media.query.options(selectinload(Media.thematiques)),
            lambda row: media_value(row, len(media.tags)),
            lambda item: [('Description', item['description'])],
            terms,
        )
    return {**result, 'terms': terms, 'kind': kind, 'counts': counts}
