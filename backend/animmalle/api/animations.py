"""Animations : liste, accueil, séquences, fiche, validation, commentaires, auteurs et export."""

from flask import Blueprint, g, request
from marshmallow import ValidationError
from sqlalchemy import func, literal, or_, select
from sqlalchemy.orm import aliased, load_only

from .. import accounts as acc
from .. import kit, notifications
from .. import search as finder
from .. import services as svc
from ..auth import directory_users, require_admin
from ..constants import EVENT_CONSULTATION, RESSOURCE_ANIMATION, Statut
from ..models import (
    Animation,
    Commentaire,
    Media,
    OutilFacilitateur,
    RelAnimSequence,
    RelAnimTag,
    RelMediaSequence,
    RelOutilSequence,
    Sequence,
    Thesaurus,
    Utilisateur,
)
from ..schemas import AnimationSchema, AuthorSchema, CommentSchema
from ..search import like
from .delivery import send_kit
from .params import (
    TaggedQuery,
    apply_sort,
    count_rows,
    id_args,
    integer_arg,
    neighbors,
    page_args,
    payload,
    statut_args,
    track,
)

bp = Blueprint('animations', __name__)


def animation_content_matches(pattern):
    """Condition SQL : le motif figure dans les informations générales, une séquence, un outil ou un média de
    l'animation.

    Paramètres :
        pattern : motif produit par `search.like_pattern`.

    Retourne :
        une expression SQLAlchemy utilisable dans un `where` sur `Animation`.
    """
    in_sequence = (
        select(RelAnimSequence.id)
        .join(Sequence, Sequence.id == RelAnimSequence.fk_sequence_id)
        .where(RelAnimSequence.fk_anim_id == Animation.id, finder.contains(Sequence.recherche, pattern))
    )
    in_outil = (
        select(RelOutilSequence.id)
        .join(RelAnimSequence, RelAnimSequence.fk_sequence_id == RelOutilSequence.fk_sequence_id)
        .join(OutilFacilitateur, OutilFacilitateur.id == RelOutilSequence.fk_outil_id)
        .where(RelAnimSequence.fk_anim_id == Animation.id, finder.contains(OutilFacilitateur.recherche, pattern))
    )
    in_media = (
        select(RelMediaSequence.id)
        .join(RelAnimSequence, RelAnimSequence.fk_sequence_id == RelMediaSequence.fk_sequence_id)
        .join(Media, Media.id == RelMediaSequence.fk_media_id)
        .where(RelAnimSequence.fk_anim_id == Animation.id, finder.contains(Media.recherche, pattern))
    )
    return or_(
        finder.contains(Animation.recherche, pattern), in_sequence.exists(), in_outil.exists(), in_media.exists()
    )


def tags_by_animation(ids):
    """Identifiants des tags de chacune des animations, dans l'ordre d'enregistrement.

    Paramètres :
        ids : identifiants d'animations.

    Retourne :
        un dictionnaire {identifiant d'animation : liste d'identifiants de tags}.
    """
    result = {key: [] for key in ids}
    if ids:
        for anim_id, tag_id in g.db.execute(
            select(RelAnimTag.fk_anim_id, RelAnimTag.fk_thes_id)
            .where(RelAnimTag.fk_anim_id.in_(ids))
            .order_by(RelAnimTag.id)
        ):
            result[anim_id].append(tag_id)
    return result


def animation_query(deep=False, filtered=True):
    """Requête filtrée de la liste, partagée avec la navigation précédente/suivante.

    Lit les paramètres de la requête HTTP (`auteur`, `statut`, `non_statut`, `q`, `duree_min`, `duree_max`, `tag`,
    `non_tag`, tri).

    Paramètres :
        deep : étend la recherche texte à tout le contenu (séquences, outils et médias rattachés).
        filtered : si faux, ne conserve que la recherche texte et la visibilité (compteurs de la recherche générale).

    Retourne :
        un `TaggedQuery` : lignes (animation, `matched`), `matched` valant 0 sans tags demandés.
    """
    query = (
        select(Animation)
        .options(
            load_only(
                Animation.id,
                Animation.titre,
                Animation.statut,
                Animation.description,
                Animation.auteurs,
                Animation.objectifs,
            )
        )
        .where(svc.visible_animations())
        .order_by(Animation.titre, Animation.id)
    )
    if filtered and 'auteur' in request.args:
        query = query.where(Animation.auteurs == request.args['auteur'])
    statuts = statut_args('statut') if filtered else set()
    if statuts:
        query = query.where(Animation.statut.in_(statuts))
    # Cases cochées en « - » : les animations portant l'un de ces statuts sont écartées.
    excluded_statuts = statut_args('non_statut') if filtered else set()
    if excluded_statuts:
        query = query.where(Animation.statut.not_in(excluded_statuts))
    # Chaque mot de chaque paramètre q est un critère supplémentaire (ET).
    for pattern, _ in finder.term_patterns(request.args.getlist('q')):
        if deep:
            query = query.where(animation_content_matches(pattern))
        else:
            query = query.where(finder.contains(Animation.recherche_liste, pattern))
    # Durée cumulée des séquences comprise entre duree_min et duree_max (bornes incluses, en minutes).
    if filtered and ('duree_min' in request.args or 'duree_max' in request.args):
        total = (
            select(func.coalesce(func.sum(Sequence.duree_minutes), 0))
            .join(RelAnimSequence, RelAnimSequence.fk_sequence_id == Sequence.id)
            .where(RelAnimSequence.fk_anim_id == Animation.id)
            .scalar_subquery()
        )
        if 'duree_min' in request.args:
            query = query.where(total >= integer_arg('duree_min', 0, minimum=0, maximum=100000))
        if 'duree_max' in request.args:
            query = query.where(total <= integer_arg('duree_max', 0, minimum=0, maximum=100000))
    tags = id_args('tag') if filtered else []
    if tags:
        counts = (
            select(RelAnimTag.fk_anim_id, func.count().label('matched'))
            .where(RelAnimTag.fk_thes_id.in_(tags))
            .group_by(RelAnimTag.fk_anim_id)
            .subquery()
        )
        query = (
            query.join(counts, counts.c.fk_anim_id == Animation.id)
            .order_by(None)
            .order_by(counts.c.matched.desc(), Animation.titre, Animation.id)
        )
        query = query.add_columns(counts.c.matched)
    else:
        query = query.add_columns(literal(0).label('matched'))
    query = apply_sort(query, Animation, Animation.titre)
    excluded_tags = id_args('non_tag') if filtered else set()
    if excluded_tags:
        query = query.where(
            ~select(RelAnimTag.id)
            .where(RelAnimTag.fk_anim_id == Animation.id, RelAnimTag.fk_thes_id.in_(excluded_tags))
            .exists()
        )
    return TaggedQuery(query, tags)


@bp.get('/animations')
def animations():
    """Liste paginée des animations visibles, avec tags, durée totale, pertinence et bornes de durée.

    Paramètres (requête) :
        page, page_size : pagination ; filtres de `animation_query`.

    Retourne :
        {'items', 'total', 'page', 'page_size', 'duree_min', 'duree_max'}.
    """
    listed = animation_query()
    page, size = page_args(50, 200)
    total = count_rows(listed.query)
    rows = g.db.execute(listed.query.offset((page - 1) * size).limit(size)).all()
    ids = [row[0].id for row in rows]
    tags_by_anim = tags_by_animation(ids)
    # Durée totale = somme des durées de séquences de chaque animation de la page.
    totals = {}
    if ids:
        totals = dict(
            g.db.execute(
                select(RelAnimSequence.fk_anim_id, func.sum(Sequence.duree_minutes))
                .join(Sequence, Sequence.id == RelAnimSequence.fk_sequence_id)
                .where(RelAnimSequence.fk_anim_id.in_(ids))
                .group_by(RelAnimSequence.fk_anim_id)
            ).all()
        )
    # Bornes des durées cumulées parmi toutes les animations visibles, indépendamment des filtres.
    # Une animation sans séquence compte pour 0 minute.
    per_animation = (
        select(func.coalesce(func.sum(Sequence.duree_minutes), 0).label('total'))
        .select_from(Animation)
        .outerjoin(RelAnimSequence, RelAnimSequence.fk_anim_id == Animation.id)
        .outerjoin(Sequence, Sequence.id == RelAnimSequence.fk_sequence_id)
        .where(svc.visible_animations())
        .group_by(Animation.id)
        .subquery()
    )
    shortest, longest = (
        int(value or 0)
        for value in g.db.execute(select(func.min(per_animation.c.total), func.max(per_animation.c.total))).one()
    )
    items = [
        {
            'id': row[0].id,
            'titre': row[0].titre,
            'statut': row[0].statut,
            'description': row[0].description,
            'objectifs': row[0].objectifs,
            'auteurs': row[0].auteurs,
            'tags': tags_by_anim[row[0].id],
            'duree_minutes': int(totals.get(row[0].id, 0)),
            'fk_duree_id': row[0].fk_duree_id,
            'pertinence': {'matched': row[1], 'requested': len(listed.tags)},
        }
        for row in rows
    ]
    return {
        'items': items,
        'total': total,
        'page': page,
        'page_size': size,
        'duree_min': shortest,
        'duree_max': longest,
    }


@bp.get('/home')
def home():
    """Encarts de la page d'accueil : dernière animation, derniers commentaires, animations à valider (admins) ou
    les siennes.

    Retourne :
        {'latest', 'comments', 'to_validate', 'mine'} (la clé non applicable vaut None).
    """
    visible = svc.visible_animations()
    recent = (Animation.date_modif.desc().nulls_last(), Animation.titre)
    latest = (
        g.db.execute(
            select(Animation.id, Animation.titre, Animation.description, Animation.auteurs, Animation.date_modif)
            .where(visible)
            .order_by(*recent)
            .limit(1)
        )
        .mappings()
        .first()
    )
    comments_rows = g.db.execute(
        select(
            Commentaire.id,
            Commentaire.date,
            Commentaire.auteur,
            Commentaire.commentaire,
            Animation.id.label('animation_id'),
            Animation.titre.label('animation_titre'),
        )
        .join(Animation, Animation.id == Commentaire.fk_id_anim_id)
        .where(visible)
        .order_by(Commentaire.date.desc(), Commentaire.id.desc())
        .limit(5)
    ).mappings()
    result = {
        'latest': None if latest is None else dict(latest),
        'comments': [dict(row) for row in comments_rows],
        'to_validate': None,
        'mine': None,
    }
    if g.is_admin:
        pending = (
            select(Animation.id, Animation.titre, Animation.date_modif)
            .where(Animation.statut == Statut.A_VALIDER)
            .order_by(*recent)
        )
        result['to_validate'] = [dict(row) for row in g.db.execute(pending).mappings()]
    else:
        mine = (
            select(Animation.id, Animation.titre, Animation.statut)
            .where(svc.authored_by_me(Animation))
            .order_by(*recent)
        )
        result['mine'] = [dict(row) for row in g.db.execute(mine).mappings()]
    return result


@bp.get('/sequences')
def sequences_list():
    """Séquences des animations visibles, pour en ajouter une copie à une autre animation.

    Filtres : `type` (partie), `approche`, `modalite` (identifiants, OU au sein d'un filtre)
    et `q` répété (ET) sur le titre, les textes et les libellés de référence.

    Retourne :
        {'items', 'total', 'page', 'page_size'} ; les séquences identiques ne sont listées qu'une fois.
    """
    type_alias, approach_alias, modality_alias = (aliased(Thesaurus) for _ in range(3))
    query = (
        select(Sequence, Animation.id, Animation.titre)
        .join(RelAnimSequence, RelAnimSequence.fk_sequence_id == Sequence.id)
        .join(Animation, Animation.id == RelAnimSequence.fk_anim_id)
        .join(type_alias, type_alias.id == Sequence.fk_type_seq_id)
        .join(approach_alias, approach_alias.id == Sequence.fk_approche_id)
        .join(modality_alias, modality_alias.id == Sequence.fk_modalite_id)
        .where(svc.visible_animations())
        .order_by(Sequence.titre, Sequence.id)
    )
    for name, column in (
        ('type', Sequence.fk_type_seq_id),
        ('approche', Sequence.fk_approche_id),
        ('modalite', Sequence.fk_modalite_id),
    ):
        values = id_args(name)
        if values:
            query = query.where(column.in_(values))
    for pattern, _ in finder.term_patterns(request.args.getlist('q')):
        query = query.where(
            or_(
                finder.contains(Sequence.recherche, pattern),
                like(Animation.titre, pattern),
                like(type_alias.label, pattern),
                like(approach_alias.label, pattern),
                like(modality_alias.label, pattern),
            )
        )
    # Les séquences au contenu identique (copies non modifiées) ne sont listées qu'une fois : la plus ancienne.
    content = (
        Sequence.titre,
        Sequence.objectifs,
        Sequence.description,
        Sequence.materiel_div,
        Sequence.duree_minutes,
        Sequence.fk_type_seq_id,
        Sequence.fk_approche_id,
        Sequence.fk_modalite_id,
    )
    ranked = (
        query.order_by(None)
        .add_columns(func.row_number().over(partition_by=content, order_by=Sequence.id).label('rank'))
        .subquery()
    )
    unique = select(ranked.c.id).where(ranked.c.rank == 1).subquery()
    query = (
        select(Sequence, Animation.id, Animation.titre)
        .join(unique, unique.c.id == Sequence.id)
        .join(RelAnimSequence, RelAnimSequence.fk_sequence_id == Sequence.id)
        .join(Animation, Animation.id == RelAnimSequence.fk_anim_id)
        .order_by(Sequence.titre, Sequence.id)
    )
    total = g.db.scalar(select(func.count()).select_from(unique))
    page, size = page_args(20, 200)
    items = []
    for seq, anim_id, anim_title in g.db.execute(query.offset((page - 1) * size).limit(size)):
        value = svc.sequence_dict(seq)
        value['animation'] = {'id': anim_id, 'titre': anim_title}
        items.append(value)
    return {'items': items, 'total': total, 'page': page, 'page_size': size}


@bp.get('/animations/<key>/neighbors')
def animation_neighbors(key):
    """Animations voisines de `key` dans la liste filtrée (mêmes paramètres que /animations).

    Paramètres :
        key : identifiant de l'animation (dans l'URL).

    Retourne :
        les voisins précédent et suivant ({id, titre}).
    """
    query = animation_query().query.with_only_columns(Animation.id, Animation.titre)
    return neighbors(g.db.execute(query).all(), key, lambda row: {'id': row[0], 'titre': row[1]})


@bp.get('/animations/<key>')
def animation(key):
    """Fiche complète d'une animation lisible par l'utilisateur ; la consultation est comptée.

    Paramètres :
        key : identifiant de l'animation (dans l'URL).

    Retourne :
        l'animation sérialisée.
    """
    item = svc.read_animation(key)
    result = svc.animation_dict(item)
    track(EVENT_CONSULTATION, RESSOURCE_ANIMATION, item.id)
    return result


def notify_pending(item):
    """Après enregistrement : prévient les administrateurs si l'animation est « À valider ».

    Paramètres :
        item : animation enregistrée.

    Retourne :
        rien.
    """
    if item.statut == Statut.A_VALIDER:
        notifications.animation_pending(acc.admin_emails(), item.id, item.titre, item.auteurs, item.description)


@bp.post('/animations')
def create_animation():
    """Crée une animation attribuée au compte connecté.

    Corps JSON : voir `AnimationSchema`.

    Retourne :
        l'animation créée, code 201.
    """
    item = svc.save_animation(payload(AnimationSchema()))
    result = svc.animation_dict(item)
    g.db.commit()
    notify_pending(item)
    return result, 201


@bp.put('/animations/<key>')
def update_animation(key):
    """Modifie une animation ; prévient les administrateurs lors du passage de « Brouillon » à « À valider ».

    Paramètres :
        key : identifiant de l'animation (dans l'URL).

    Corps JSON : voir `AnimationSchema`.

    Retourne :
        l'animation mise à jour.
    """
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
    """Supprime une animation.

    Paramètres :
        key : identifiant de l'animation (dans l'URL).

    Retourne :
        une réponse vide, code 204.
    """
    svc.delete_animation(svc.get(Animation, key))
    g.db.commit()
    return '', 204


@bp.post('/animations/<key>/validate')
def validate_animation(key):
    """Valide une animation (administrateurs uniquement).

    Paramètres :
        key : identifiant de l'animation (dans l'URL).

    Retourne :
        l'animation validée.
    """
    require_admin()
    item = svc.get(Animation, key)
    svc.validate_animation(item)
    g.db.commit()
    return svc.animation_dict(item)


@bp.put('/animations/<key>/author')
def change_author(key):
    """Attribue l'animation à un autre compte (administrateurs uniquement).

    Paramètres :
        key : identifiant de l'animation (dans l'URL).

    Corps JSON : `utilisateur_id` ou `auteurs` (nom exact).

    Retourne :
        l'animation mise à jour.
    """
    require_admin()
    data = payload(AuthorSchema())
    item = svc.get(Animation, key)
    svc.change_author(item, acc.author_account(data))
    g.db.commit()
    return svc.animation_dict(item)


@bp.get('/animations/<key>/comments')
def comments(key):
    """Commentaires d'une animation, du plus ancien au plus récent.

    Paramètres :
        key : identifiant de l'animation (dans l'URL).

    Retourne :
        {'items': commentaires}.
    """
    svc.read_animation(key)
    return {
        'items': CommentSchema(many=True).dump(
            g.db.scalars(
                select(Commentaire).where(Commentaire.fk_id_anim_id == key).order_by(Commentaire.date, Commentaire.id)
            )
        )
    }


@bp.post('/animations/<key>/comments')
def add_comment(key):
    """Ajoute un commentaire ; le créateur de l'animation en est prévenu, sauf s'il en est l'auteur.

    Paramètres :
        key : identifiant de l'animation (dans l'URL).

    Corps JSON : commentaire.

    Retourne :
        le commentaire créé, code 201.
    """
    animation = svc.read_animation(key)
    item = svc.add_comment(animation, payload(CommentSchema()))
    g.db.commit()
    result = CommentSchema().dump(item)
    # Le créateur n'est pas prévenu de ses propres commentaires.
    if not svc.is_author(animation):
        notifications.animation_commented(
            acc.author_emails(animation), animation.id, animation.titre, item.auteur, item.commentaire
        )
    return result, 201


@bp.delete('/animations/<key>/comments/<int:comment_id>')
def remove_comment(key, comment_id):
    """Supprime un commentaire (son auteur ou un administrateur).

    Paramètres :
        key : identifiant de l'animation (dans l'URL).
        comment_id : identifiant du commentaire (dans l'URL).

    Retourne :
        une réponse vide, code 204.
    """
    svc.remove_comment(key, comment_id)
    g.db.commit()
    return '', 204


def known_authors(prefix):
    """Auteurs connus dont le nom commence par `prefix` (sans accents ni casse), sans exposer l'annuaire complet.

    Paramètres :
        prefix : début du nom saisi.

    Retourne :
        la liste (100 au plus) des noms d'auteurs d'animations visibles.
    """
    prefix = finder.fold(prefix)
    names = g.db.scalars(
        select(Animation.auteurs).where(svc.visible_animations()).distinct().order_by(Animation.auteurs)
    )
    return [name for name in names if finder.fold(name).startswith(prefix)][:100]


@bp.get('/authors')
def authors():
    """Autocomplétion des auteurs d'animations.

    Paramètres (requête) :
        q : début du nom.

    Retourne :
        {'items': noms}.
    """
    return {'items': known_authors(request.args.get('q', ''))}


@bp.get('/users')
def users():
    """Autocomplétion des personnes à qui attribuer une fiche (administrateurs uniquement) : annuaire ou auteurs
    connus, plus comptes extérieurs.

    Paramètres (requête) :
        q : début du nom (2 à 100 caractères).

    Retourne :
        {'items': noms triés, 'source': `directory` ou `authors`}.
    """
    require_admin()
    prefix = request.args.get('q', '').strip()
    if not 2 <= len(prefix) <= 100:
        raise ValidationError({'q': ['Saisir entre 2 et 100 caractères.']})
    result = directory_users(prefix)
    if result is None:
        result, source = known_authors(request.args.get('q', '')), 'authors'
    else:
        source = 'directory'
    # Les comptes extérieurs peuvent aussi se voir attribuer une fiche.
    externals = [
        name
        for name in g.db.scalars(select(Utilisateur.nom).where(Utilisateur.origine == 'externe'))
        if finder.fold(name).startswith(finder.fold(prefix))
    ]
    return {'items': sorted({*result, *externals}), 'source': source}


@bp.get('/animations/<key>/download')
def export_animation(key):
    """Télécharge la fiche d'une animation (Word ou PDF).

    Paramètres :
        key : identifiant de l'animation (dans l'URL).

    Retourne :
        le fichier généré, envoyé comme pièce jointe.
    """
    item = svc.read_animation(key)
    return send_kit(
        item, kit.animation_fiche(item), item.titre, 'animation', RESSOURCE_ANIMATION, formats=('docx', 'pdf')
    )
