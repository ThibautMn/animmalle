"""Médiathèque."""
from flask import Blueprint, g, request, send_file
from sqlalchemy import select, delete, distinct, func, literal, or_
from sqlalchemy.orm import aliased, selectinload

from ..auth import require_admin
from ..constants import RESSOURCE_MEDIA
from ..models import Media, Thesaurus, RelMediaSequence, RelMediaThematique
from ..schemas import MediaSchema
from .. import services as svc
from .. import files
from .. import kit
from .. import search as finder
from ..search import like
from .params import (TaggedQuery, apply_sort, filter_reference, id_args, multipart_data, neighbors, paginate_query,
                     payload, upload_file)

bp = Blueprint('media', __name__)


def media_query(filtered=True):
    """Médias filtrés (types, thématiques, recherche texte) et triés, en SQL ; 2e colonne : thématiques trouvées.

    Sans tri explicite, les thématiques demandées classent d'abord les médias qui en portent le plus.
    """
    type_alias = aliased(Thesaurus)
    query = select(Media).outerjoin(type_alias, type_alias.id == Media.fk_type_mat_id)
    query = filter_reference(query, Media.fk_type_mat_id, 'type', 'non_type', filtered)
    for pattern, extension in finder.term_patterns(request.args.getlist('q')):
        theme_alias = aliased(Thesaurus)
        theme = (select(RelMediaThematique.id)
                 .join(theme_alias, theme_alias.id == RelMediaThematique.fk_thes_id)
                 .where(RelMediaThematique.fk_media_id == Media.id, like(theme_alias.label, pattern)))
        query = query.where(or_(finder.contains(Media.recherche, pattern), like(Media.url, extension),
                                like(type_alias.label, pattern), theme.exists()))
    tags = id_args('tag') if filtered else set()
    if tags:
        counts = (select(RelMediaThematique.fk_media_id, func.count(distinct(RelMediaThematique.fk_thes_id)).label('matched'))
                  .where(RelMediaThematique.fk_thes_id.in_(tags)).group_by(RelMediaThematique.fk_media_id).subquery())
        query = query.join(counts, counts.c.fk_media_id == Media.id).add_columns(counts.c.matched)
        ordered = (counts.c.matched.desc(), Media.nom, Media.id)
    else:
        query = query.add_columns(literal(0).label('matched'))
        ordered = (Media.nom, Media.id)
    excluded_tags = id_args('non_tag') if filtered else set()
    if excluded_tags:
        query = query.where(~select(RelMediaThematique.id).where(RelMediaThematique.fk_media_id == Media.id,
                                                                RelMediaThematique.fk_thes_id.in_(excluded_tags)).exists())
    return TaggedQuery(apply_sort(query.order_by(*ordered), Media, Media.nom), tags)


def media_value(row, requested=0):
    """Média sérialisé et pertinence (thématiques demandées trouvées) d'une ligne de `media_query`."""
    return {**svc.media_dict(row[0]), 'pertinence': {'matched': row[1], 'requested': requested}}


@bp.get('/media')
def media_list():
    media = media_query()
    query = media.query.options(selectinload(Media.thematiques))
    return paginate_query(query, lambda row: media_value(row, len(media.tags)))


@bp.get('/media/<int:key>/neighbors')
def media_neighbors(key):
    """Médias voisins de `key` dans la liste filtrée (mêmes paramètres que /media) : identifiants nus."""
    rows = g.db.execute(media_query().query.with_only_columns(Media.id)).all()
    return neighbors(rows, key)


@bp.get('/media/<int:key>')
def media(key):
    return svc.media_dict(svc.get(Media, key))


@bp.post('/media')
def create_media():
    item = svc.save_media(multipart_data(MediaSchema()))
    if file := request.files.get('file'):
        item.url = files.store_upload(file)
    svc.claim(RESSOURCE_MEDIA, item.id)
    result = svc.media_dict(item)
    g.db.commit()
    return result, 201


@bp.put('/media/<int:key>')
def update_media(key):
    svc.require_owner(RESSOURCE_MEDIA, key)
    item = svc.save_media(payload(MediaSchema()), svc.get(Media, key))
    result = svc.media_dict(item)
    g.db.commit()
    return result


@bp.delete('/media/<int:key>')
def remove_media(key):
    require_admin()
    item = svc.get(Media, key)
    for model in (RelMediaSequence, RelMediaThematique):
        g.db.execute(delete(model).where(model.fk_media_id == key))
    svc.release(RESSOURCE_MEDIA, key)
    g.db.delete(item)
    g.db.commit()
    # Garder les fichiers : d'autres notices peuvent les référencer.
    return '', 204


@bp.post('/media/<int:key>/file')
def upload_media(key):
    svc.require_owner(RESSOURCE_MEDIA, key)
    return svc.media_dict(upload_file(svc.get(Media, key)))


@bp.get('/media/<int:key>/preview')
def preview_media(key):
    source, mime = files.preview_file(svc.get(Media, key), native=request.args.get('natif') == '1')
    response = send_file(source, mimetype=mime, download_name='apercu.pdf' if mime == 'application/pdf' else None)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


@bp.get('/media/<int:key>/thumbnail')
def thumbnail_media(key):
    response = send_file(files.thumbnail_file(svc.get(Media, key)), mimetype='image/jpeg')
    response.headers['Cache-Control'] = 'private, max-age=86400'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


@bp.get('/media/<int:key>/file')
def download_media(key):
    source = files.media_path(svc.get(Media, key))
    return send_file(source, as_attachment=True, download_name=source.name)


@bp.get('/media/<int:key>/download')
def export_media(key):
    item = svc.get(Media, key)
    return send_file(kit.export_kit(kit.media_fiche(item)), mimetype='application/zip', as_attachment=True,
                     download_name=kit.safe_name(item.nom, 'media') + '.zip')
