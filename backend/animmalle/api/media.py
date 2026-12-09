"""Médiathèque."""

from flask import Blueprint, g, request
from sqlalchemy import distinct, func, literal, or_, select
from sqlalchemy.orm import aliased, selectinload

from .. import kit
from .. import search as finder
from .. import services as svc
from ..auth import require_admin
from ..constants import RESSOURCE_MEDIA
from ..models import Media, RelMediaThematique, Thesaurus
from ..schemas import MediaSchema
from ..search import like
from .delivery import send_kit, send_original, send_preview, send_thumbnail
from .params import (
    TaggedQuery,
    apply_sort,
    filter_reference,
    id_args,
    multipart_data,
    neighbors,
    paginate_query,
    payload,
    upload_file,
)

bp = Blueprint('media', __name__)


def media_query(filtered=True):
    """Médias filtrés (types, thématiques, recherche texte) et triés, en SQL.

    Sans tri explicite, les thématiques demandées classent d'abord les médias qui en portent le plus.

    Paramètres :
        filtered : si faux, ignore les filtres de type et de thématique (compteurs de la recherche générale).

    Retourne :
        un `TaggedQuery` : lignes (média, thématiques trouvées).
    """
    type_alias = aliased(Thesaurus)
    query = select(Media).outerjoin(type_alias, type_alias.id == Media.fk_type_mat_id)
    query = filter_reference(query, Media.fk_type_mat_id, 'type', 'non_type', filtered)
    for pattern, extension in finder.term_patterns(request.args.getlist('q')):
        theme_alias = aliased(Thesaurus)
        theme = (
            select(RelMediaThematique.id)
            .join(theme_alias, theme_alias.id == RelMediaThematique.fk_thes_id)
            .where(RelMediaThematique.fk_media_id == Media.id, like(theme_alias.label, pattern))
        )
        query = query.where(
            or_(
                finder.contains(Media.recherche, pattern),
                like(Media.url, extension),
                like(type_alias.label, pattern),
                theme.exists(),
            )
        )
    tags = id_args('tag') if filtered else set()
    if tags:
        counts = (
            select(RelMediaThematique.fk_media_id, func.count(distinct(RelMediaThematique.fk_thes_id)).label('matched'))
            .where(RelMediaThematique.fk_thes_id.in_(tags))
            .group_by(RelMediaThematique.fk_media_id)
            .subquery()
        )
        query = query.join(counts, counts.c.fk_media_id == Media.id).add_columns(counts.c.matched)
        ordered = (counts.c.matched.desc(), Media.nom, Media.id)
    else:
        query = query.add_columns(literal(0).label('matched'))
        ordered = (Media.nom, Media.id)
    excluded_tags = id_args('non_tag') if filtered else set()
    if excluded_tags:
        query = query.where(
            ~select(RelMediaThematique.id)
            .where(RelMediaThematique.fk_media_id == Media.id, RelMediaThematique.fk_thes_id.in_(excluded_tags))
            .exists()
        )
    return TaggedQuery(apply_sort(query.order_by(*ordered), Media, Media.nom), tags)


def media_value(row, requested=0):
    """Média sérialisé et pertinence (thématiques demandées trouvées) d'une ligne de `media_query`.

    Paramètres :
        row : ligne (média, nombre de thématiques trouvées).
        requested : nombre de thématiques demandées.

    Retourne :
        un dictionnaire sérialisable avec la clé `pertinence`.
    """
    return {**svc.media_dict(row[0]), 'pertinence': {'matched': row[1], 'requested': requested}}


@bp.get('/media')
def media_list():
    """Liste paginée des médias filtrés.

    Retourne :
        {'items', 'total', 'page', 'page_size'}.
    """
    media = media_query()
    query = media.query.options(selectinload(Media.thematiques))
    return paginate_query(query, lambda row: media_value(row, len(media.tags)))


@bp.get('/media/<int:key>/neighbors')
def media_neighbors(key):
    """Médias voisins de `key` dans la liste filtrée (mêmes paramètres que /media) : identifiants nus.

    Paramètres :
        key : identifiant du média (dans l'URL).

    Retourne :
        {'found', 'position', 'total', 'previous', 'next'}.
    """
    rows = g.db.execute(media_query().query.with_only_columns(Media.id)).all()
    return neighbors(rows, key)


@bp.get('/media/<int:key>')
def media(key):
    """Fiche d'un média.

    Paramètres :
        key : identifiant du média (dans l'URL).

    Retourne :
        le média sérialisé.
    """
    return svc.media_dict(svc.get(Media, key))


@bp.post('/media')
def create_media():
    """Crée un média, avec fichier facultatif, attribué au compte connecté.

    Corps : JSON, ou multipart avec `data` (JSON) et `file`.

    Retourne :
        le média créé, code 201.
    """
    item = svc.create_media(multipart_data(MediaSchema()), request.files.get('file'))
    result = svc.media_dict(item)
    g.db.commit()
    return result, 201


@bp.put('/media/<int:key>')
def update_media(key):
    """Modifie un média (son créateur ou un administrateur).

    Paramètres :
        key : identifiant du média (dans l'URL).

    Corps JSON : voir `MediaSchema`.

    Retourne :
        le média mis à jour.
    """
    svc.require_owner(RESSOURCE_MEDIA, key)
    item = svc.save_media(payload(MediaSchema()), svc.get(Media, key))
    result = svc.media_dict(item)
    g.db.commit()
    return result


@bp.delete('/media/<int:key>')
def remove_media(key):
    """Supprime un média (administrateurs uniquement).

    Paramètres :
        key : identifiant du média (dans l'URL).

    Retourne :
        une réponse vide, code 204.
    """
    require_admin()
    svc.delete_media(svc.get(Media, key))
    g.db.commit()
    return '', 204


@bp.post('/media/<int:key>/file')
def upload_media(key):
    """Remplace le fichier d'un média (son créateur ou un administrateur).

    Paramètres :
        key : identifiant du média (dans l'URL).

    Corps multipart : `file`.

    Retourne :
        le média mis à jour.
    """
    svc.require_owner(RESSOURCE_MEDIA, key)
    return svc.media_dict(upload_file(svc.get(Media, key)))


@bp.get('/media/<int:key>/preview')
def preview_media(key):
    """Aperçu du fichier d'un média.

    Paramètres :
        key : identifiant du média (dans l'URL).

    Retourne :
        la réponse fichier (voir `send_preview`).
    """
    return send_preview(svc.get(Media, key))


@bp.get('/media/<int:key>/thumbnail')
def thumbnail_media(key):
    """Vignette d'un média.

    Paramètres :
        key : identifiant du média (dans l'URL).

    Retourne :
        la vignette JPEG.
    """
    return send_thumbnail(svc.get(Media, key))


@bp.get('/media/<int:key>/file')
def download_media(key):
    """Fichier d'origine d'un média.

    Paramètres :
        key : identifiant du média (dans l'URL).

    Retourne :
        le fichier, en pièce jointe.
    """
    return send_original(svc.get(Media, key))


@bp.get('/media/<int:key>/download')
def export_media(key):
    """Kit ZIP d'un média (fiche et fichier).

    Paramètres :
        key : identifiant du média (dans l'URL).

    Retourne :
        l'archive ZIP, en pièce jointe.
    """
    item = svc.get(Media, key)
    return send_kit(item, kit.media_fiche(item), item.nom, 'media')
