"""Animations : liste, accueil, séquences, fiche, validation, commentaires, auteurs et export."""
from datetime import date

from flask import Blueprint, abort, g, request, send_file
from marshmallow import ValidationError
from sqlalchemy import select, or_, func
from sqlalchemy.orm import aliased, load_only

from ..auth import directory_users, require_admin
from ..constants import (EVENT_CONSULTATION, EVENT_TELECHARGEMENT, RESSOURCE_ANIMATION,
                         Statut)
from ..models import (Animation, Media, OutilFacilitateur, Thesaurus, Commentaire,
                      RelMediaSequence, RelAnimTag, RelAnimSequence, RelOutilSequence, Sequence, Utilisateur)
from ..schemas import AnimationSchema, SequenceSchema, CommentSchema, AuthorSchema
from .. import accounts as acc
from .. import services as svc
from .. import notifications
from .. import kit
from .. import search as finder
from .params import apply_sort, id_args, integer_arg, like, payload, search_terms, track

bp = Blueprint('animations', __name__)


def animation_content_matches(pattern):
    """Le motif figure dans les informations générales, une séquence, un outil ou un média de l'animation."""
    in_sequence = (select(RelAnimSequence.id)
                   .join(Sequence, Sequence.id == RelAnimSequence.fk_sequence_id)
                   .where(RelAnimSequence.fk_anim_id == Animation.id, finder.contains(Sequence.recherche, pattern)))
    in_outil = (select(RelOutilSequence.id)
                .join(RelAnimSequence, RelAnimSequence.fk_sequence_id == RelOutilSequence.fk_sequence_id)
                .join(OutilFacilitateur, OutilFacilitateur.id == RelOutilSequence.fk_outil_id)
                .where(RelAnimSequence.fk_anim_id == Animation.id, finder.contains(OutilFacilitateur.recherche, pattern)))
    in_media = (select(RelMediaSequence.id)
                .join(RelAnimSequence, RelAnimSequence.fk_sequence_id == RelMediaSequence.fk_sequence_id)
                .join(Media, Media.id == RelMediaSequence.fk_media_id)
                .where(RelAnimSequence.fk_anim_id == Animation.id, finder.contains(Media.recherche, pattern)))
    return or_(finder.contains(Animation.recherche, pattern), in_sequence.exists(), in_outil.exists(), in_media.exists())


def animation_query(deep=False, filtered=True):
    """Requête filtrée de la liste, partagée avec la navigation précédente/suivante.

    `deep` étend la recherche texte à tout le contenu (séquences, outils et médias rattachés) ;
    `filtered=False` ne conserve que la recherche texte et la visibilité (compteurs de la recherche générale).
    """
    query = select(Animation).options(load_only(Animation.id, Animation.titre, Animation.statut,
                                                 Animation.description, Animation.auteurs,
                                                 Animation.objectifs)).where(svc.visible_animations()).order_by(Animation.titre, Animation.id)
    if filtered and 'auteur' in request.args:
        query = query.where(Animation.auteurs == request.args['auteur'])
    statuts = request.args.getlist('statut') if filtered else []
    if statuts:
        try:
            values = {int(value) for value in statuts}
        except ValueError:
            raise ValidationError({'statut': ['Entier requis.']}) from None
        if not values <= set(Statut):
            raise ValidationError({'statut': ['Valeur hors limites.']})
        query = query.where(Animation.statut.in_(values))
    # Cases cochées en « - » : les animations portant l'un de ces statuts sont écartées.
    excluded_statuts = id_args('non_statut') if filtered else set()
    if excluded_statuts:
        if not excluded_statuts <= set(Statut):
            raise ValidationError({'non_statut': ['Valeur hors limites.']})
        query = query.where(Animation.statut.not_in(excluded_statuts))
    # Chaque mot de chaque paramètre q est un critère supplémentaire (ET).
    for word in finder.split_terms(request.args.getlist('q')):
        pattern = finder.like_pattern(word)
        if deep:
            query = query.where(animation_content_matches(pattern))
        else:
            query = query.where(finder.contains(Animation.recherche_liste, pattern))
    # Durée cumulée des séquences comprise entre duree_min et duree_max (bornes incluses, en minutes).
    if filtered and ('duree_min' in request.args or 'duree_max' in request.args):
        total = (select(func.coalesce(func.sum(Sequence.duree_minutes), 0))
                 .join(RelAnimSequence, RelAnimSequence.fk_sequence_id == Sequence.id)
                 .where(RelAnimSequence.fk_anim_id == Animation.id).scalar_subquery())
        if 'duree_min' in request.args:
            query = query.where(total >= integer_arg('duree_min', 0, minimum=0, maximum=100000))
        if 'duree_max' in request.args:
            query = query.where(total <= integer_arg('duree_max', 0, minimum=0, maximum=100000))
    tags = id_args('tag') if filtered else []
    if tags:
        counts = (select(RelAnimTag.fk_anim_id, func.count().label('matched'))
                  .where(RelAnimTag.fk_thes_id.in_(tags)).group_by(RelAnimTag.fk_anim_id).subquery())
        query = (query.join(counts, counts.c.fk_anim_id == Animation.id)
                 .order_by(None).order_by(counts.c.matched.desc(), Animation.titre, Animation.id))
        query = query.add_columns(counts.c.matched)
    query = apply_sort(query, Animation, Animation.titre)
    excluded_tags = id_args('non_tag') if filtered else set()
    if excluded_tags:
        query = query.where(~select(RelAnimTag.id).where(RelAnimTag.fk_anim_id == Animation.id,
                                                          RelAnimTag.fk_thes_id.in_(excluded_tags)).exists())
    return query, tags


@bp.get('/animations')
def animations():
    query, tags = animation_query()
    page = integer_arg('page', 1)
    size = integer_arg('page_size', 50, maximum=200)
    total = g.db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    query = query.offset((page - 1) * size).limit(size)
    rows = g.db.execute(query).all()
    ids = [row[0].id for row in rows]
    tags_by_anim = {key: [] for key in ids}
    if ids:
        for anim_id, tag_id in g.db.execute(select(RelAnimTag.fk_anim_id, RelAnimTag.fk_thes_id)
                                            .where(RelAnimTag.fk_anim_id.in_(ids)).order_by(RelAnimTag.id)):
            tags_by_anim[anim_id].append(tag_id)
    # Durée totale = somme des durées de séquences de chaque animation de la page.
    totals = {}
    if ids:
        totals = dict(g.db.execute(select(RelAnimSequence.fk_anim_id, func.sum(Sequence.duree_minutes))
                                   .join(Sequence, Sequence.id == RelAnimSequence.fk_sequence_id)
                                   .where(RelAnimSequence.fk_anim_id.in_(ids))
                                   .group_by(RelAnimSequence.fk_anim_id)).all())
    # Bornes des durées cumulées parmi toutes les animations visibles, indépendamment des filtres.
    # Une animation sans séquence compte pour 0 minute.
    per_animation = (select(func.coalesce(func.sum(Sequence.duree_minutes), 0).label('total'))
                     .select_from(Animation)
                     .outerjoin(RelAnimSequence, RelAnimSequence.fk_anim_id == Animation.id)
                     .outerjoin(Sequence, Sequence.id == RelAnimSequence.fk_sequence_id)
                     .where(svc.visible_animations()).group_by(Animation.id).subquery())
    shortest, longest = (int(value or 0) for value in g.db.execute(
        select(func.min(per_animation.c.total), func.max(per_animation.c.total))).one())
    items = [{'id': row[0].id, 'titre': row[0].titre, 'statut': row[0].statut,
              'description': row[0].description, 'objectifs': row[0].objectifs, 'auteurs': row[0].auteurs,
              'tags': tags_by_anim[row[0].id], 'duree_minutes': int(totals.get(row[0].id, 0)),
              'fk_duree_id': row[0].fk_duree_id,
              'pertinence': {'matched': row[1] if tags else 0, 'requested': len(tags)}}
             for row in rows]
    return {'items': items, 'total': total, 'page': page, 'page_size': size, 'duree_min': shortest, 'duree_max': longest}


@bp.get('/home')
def home():
    """Encarts de la page d'accueil : derniers commentaires et animations, animations à valider (admins)."""
    visible = svc.visible_animations()
    latest = g.db.execute(select(Animation.id, Animation.titre, Animation.description, Animation.auteurs,
                                 Animation.date_modif).where(visible)
                          .order_by(Animation.date_modif.desc().nulls_last(), Animation.titre).limit(1)).first()
    comments_rows = g.db.execute(select(Commentaire.id, Commentaire.date, Commentaire.auteur, Commentaire.commentaire,
                                        Animation.id, Animation.titre)
                                 .join(Animation, Animation.id == Commentaire.fk_id_anim_id).where(visible)
                                 .order_by(Commentaire.date.desc(), Commentaire.id.desc()).limit(5)).all()
    result = {'latest': None if latest is None else {'id': latest[0], 'titre': latest[1], 'description': latest[2],
                                                     'auteurs': latest[3], 'date_modif': latest[4]},
              'comments': [{'id': row[0], 'date': row[1], 'auteur': row[2], 'commentaire': row[3],
                            'animation_id': row[4], 'animation_titre': row[5]} for row in comments_rows],
              'to_validate': None, 'mine': None}
    if g.is_admin:
        pending = select(Animation.id, Animation.titre, Animation.date_modif).where(Animation.statut == Statut.A_VALIDER).order_by(
            Animation.date_modif.desc().nulls_last(), Animation.titre)
        result['to_validate'] = [{'id': row[0], 'titre': row[1], 'date_modif': row[2]} for row in g.db.execute(pending)]
    else:
        mine = (select(Animation.id, Animation.titre, Animation.statut).where(Animation.auteurs == g.user['name'])
                .order_by(Animation.date_modif.desc().nulls_last(), Animation.titre))
        result['mine'] = [{'id': row[0], 'titre': row[1], 'statut': row[2]} for row in g.db.execute(mine)]
    return result


@bp.get('/sequences')
def sequences_list():
    """Séquences des animations visibles, pour en ajouter une copie à une autre animation.

    Filtres : `type` (partie), `approche`, `modalite` (identifiants, OU au sein d'un filtre)
    et `q` répété (ET) sur le titre, les textes et les libellés de référence.
    """
    type_alias, approach_alias, modality_alias = (aliased(Thesaurus) for _ in range(3))
    query = (select(Sequence, Animation.id, Animation.titre)
             .join(RelAnimSequence, RelAnimSequence.fk_sequence_id == Sequence.id)
             .join(Animation, Animation.id == RelAnimSequence.fk_anim_id)
             .join(type_alias, type_alias.id == Sequence.fk_type_seq_id)
             .join(approach_alias, approach_alias.id == Sequence.fk_approche_id)
             .join(modality_alias, modality_alias.id == Sequence.fk_modalite_id)
             .where(svc.visible_animations())
             .order_by(Sequence.titre, Sequence.id))
    for name, column in (('type', Sequence.fk_type_seq_id), ('approche', Sequence.fk_approche_id),
                         ('modalite', Sequence.fk_modalite_id)):
        values = id_args(name)
        if values:
            query = query.where(column.in_(values))
    for pattern, _ in search_terms():
        query = query.where(or_(
            finder.contains(Sequence.recherche, pattern),
            like(Animation.titre, pattern), like(type_alias.label, pattern),
            like(approach_alias.label, pattern), like(modality_alias.label, pattern)))
    # Les séquences au contenu identique (copies non modifiées) ne sont listées qu'une fois : la plus ancienne.
    content = (Sequence.titre, Sequence.objectifs, Sequence.description, Sequence.materiel_div, Sequence.duree_minutes,
               Sequence.fk_type_seq_id, Sequence.fk_approche_id, Sequence.fk_modalite_id)
    ranked = (query.order_by(None)
              .add_columns(func.row_number().over(partition_by=content, order_by=Sequence.id).label('rank'))
              .subquery())
    unique = (select(ranked.c.id).where(ranked.c.rank == 1).subquery())
    query = (select(Sequence, Animation.id, Animation.titre)
             .join(unique, unique.c.id == Sequence.id)
             .join(RelAnimSequence, RelAnimSequence.fk_sequence_id == Sequence.id)
             .join(Animation, Animation.id == RelAnimSequence.fk_anim_id)
             .order_by(Sequence.titre, Sequence.id))
    total = g.db.scalar(select(func.count()).select_from(unique))
    page = integer_arg('page', 1)
    size = integer_arg('page_size', 20, maximum=200)
    items = []
    for seq, anim_id, anim_title in g.db.execute(query.offset((page - 1) * size).limit(size)):
        value = SequenceSchema(exclude=['materiel', 'outils']).dump(seq)
        value['materiel'] = [mat.id for mat in seq.materiel]
        value['outils'] = [outil.id for outil in seq.outils]
        value['animation'] = {'id': anim_id, 'titre': anim_title}
        items.append(value)
    return {'items': items, 'total': total, 'page': page, 'page_size': size}


@bp.get('/animations/<key>/neighbors')
def animation_neighbors(key):
    """Animations voisines de `key` dans la liste filtrée (mêmes paramètres que /animations)."""
    query, _ = animation_query()
    rows = [(row[0].id, row[0].titre) for row in g.db.execute(query)]
    position = next((index for index, row in enumerate(rows) if row[0] == key), None)
    if position is None:
        return {'found': False, 'previous': None, 'next': None, 'position': None, 'total': len(rows)}

    def brief(row):
        return {'id': row[0], 'titre': row[1]} if row else None
    return {'found': True, 'position': position + 1, 'total': len(rows),
            'previous': brief(rows[position - 1] if position > 0 else None),
            'next': brief(rows[position + 1] if position + 1 < len(rows) else None)}


@bp.get('/animations/<key>')
def animation(key):
    item = svc.read_animation(key)
    result = svc.animation_dict(item)
    track(EVENT_CONSULTATION, RESSOURCE_ANIMATION, item.id)
    return result


def notify_pending(item):
    """Après enregistrement : prévient les administrateurs si l'animation est « À valider »."""
    if item.statut == Statut.A_VALIDER:
        notifications.animation_pending(acc.admin_emails(), item.id, item.titre, item.auteurs,
                                        item.description)


@bp.post('/animations')
def create_animation():
    item = svc.save_animation(payload(AnimationSchema()))
    result = svc.animation_dict(item)
    g.db.commit()
    notify_pending(item)
    return result, 201


@bp.put('/animations/<key>')
def update_animation(key):
    item = svc.get(Animation, key)
    previous = item.statut
    item = svc.save_animation(payload(AnimationSchema()), item)
    result = svc.animation_dict(item)
    g.db.commit()
    # Seul le passage de « Brouillon » à « À valider » est signalé, pas les modifications suivantes.
    if previous == Statut.BROUILLON:
        notify_pending(item)
    return result


@bp.delete('/animations/<key>')
def remove_animation(key):
    svc.delete_animation(svc.get(Animation, key))
    g.db.commit()
    return '', 204


@bp.post('/animations/<key>/validate')
def validate_animation(key):
    require_admin()
    item = svc.get(Animation, key)
    item.statut = Statut.VALIDEE
    item.date_modif = date.today()
    g.db.commit()
    return svc.animation_dict(item)


@bp.put('/animations/<key>/author')
def change_author(key):
    require_admin()
    data = payload(AuthorSchema())
    item = svc.get(Animation, key)
    item.auteurs = data['auteurs']
    item.date_modif = date.today()
    g.db.commit()
    return svc.animation_dict(item)


@bp.get('/animations/<key>/comments')
def comments(key):
    svc.read_animation(key)
    return {'items': CommentSchema(many=True).dump(g.db.scalars(select(Commentaire).where(Commentaire.fk_id_anim_id == key).order_by(Commentaire.date, Commentaire.id)))}


@bp.post('/animations/<key>/comments')
def add_comment(key):
    animation = svc.read_animation(key)
    item = Commentaire(fk_id_anim_id=key, auteur=g.user['name'], date=date.today(), **payload(CommentSchema()))
    g.db.add(item)
    g.db.commit()
    result = CommentSchema().dump(item)
    # Le créateur n'est pas prévenu de ses propres commentaires.
    if animation.auteurs != item.auteur:
        notifications.animation_commented(acc.emails_by_name(animation.auteurs), animation.id, animation.titre,
                                          item.auteur, item.commentaire)
    return result, 201


@bp.delete('/animations/<key>/comments/<int:comment_id>')
def remove_comment(key, comment_id):
    svc.read_animation(key)
    item = svc.get(Commentaire, comment_id)
    if item.fk_id_anim_id != key:
        abort(404)
    if not g.is_admin and item.auteur != g.user['name']:
        abort(403)
    g.db.delete(item)
    g.db.commit()
    return '', 204


def known_authors(prefix):
    """Auteurs connus dont le nom commence par `prefix` (sans accents ni casse), sans exposer l'annuaire complet."""
    prefix = finder.fold(prefix)
    names = g.db.scalars(select(Animation.auteurs).distinct().order_by(Animation.auteurs))
    return [name for name in names if finder.fold(name).startswith(prefix)][:100]


@bp.get('/authors')
def authors():
    return {'items': known_authors(request.args.get('q', ''))}


@bp.get('/users')
def users():
    prefix = request.args.get('q', '').strip()
    if not 2 <= len(prefix) <= 100:
        raise ValidationError({'q': ['Saisir entre 2 et 100 caractères.']})
    result = directory_users(prefix)
    if result is None:
        result, source = known_authors(request.args.get('q', '')), 'authors'
    else:
        source = 'directory'
    # Les comptes extérieurs peuvent aussi se voir attribuer une fiche.
    externals = [name for name in g.db.scalars(select(Utilisateur.nom).where(Utilisateur.origine == 'externe'))
                 if finder.fold(name).startswith(finder.fold(prefix))]
    return {'items': sorted({*result, *externals}), 'source': source}


@bp.get('/animations/<key>/download')
def export_animation(key):
    item = svc.read_animation(key)
    archive = kit.export_kit(kit.animation_fiche(item), formats=('docx', 'pdf'))
    track(EVENT_TELECHARGEMENT, RESSOURCE_ANIMATION, item.id)
    return send_file(archive, mimetype='application/zip', as_attachment=True,
                     download_name=kit.safe_name(item.titre, 'animation') + '.zip')
