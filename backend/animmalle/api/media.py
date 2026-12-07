"""Médiathèque."""
from flask import Blueprint, g, request, send_file
from sqlalchemy import select, delete, or_
from sqlalchemy.orm import aliased, selectinload

from ..auth import require_admin
from ..constants import RESSOURCE_MEDIA
from ..models import Media, Thesaurus, RelMediaSequence, RelMediaThematique
from ..schemas import MediaSchema
from .. import services as svc
from .. import files
from .. import kit
from .. import search as finder
from .params import apply_sort, id_args, like, multipart_data, paginate, payload, search_terms, sort_args, upload_file

bp = Blueprint('media', __name__)


def media_query(filtered=True):
    """Requête des médias filtrés en SQL (types, recherche texte) et triés ; les thématiques sont filtrées ensuite."""
    type_alias = aliased(Thesaurus)
    query = select(Media).outerjoin(type_alias, type_alias.id == Media.fk_type_mat_id).order_by(Media.nom, Media.id)
    types = id_args('type') if filtered else []
    if types:
        query = query.where(Media.fk_type_mat_id.in_(types))
    excluded_types = id_args('non_type') if filtered else set()
    if excluded_types:
        query = query.where(or_(Media.fk_type_mat_id.is_(None), Media.fk_type_mat_id.not_in(excluded_types)))
    for pattern, extension in search_terms():
        theme_alias = aliased(Thesaurus)
        theme = (select(RelMediaThematique.id)
                 .join(theme_alias, theme_alias.id == RelMediaThematique.fk_thes_id)
                 .where(RelMediaThematique.fk_media_id == Media.id, like(theme_alias.label, pattern)))
        query = query.where(or_(finder.contains(Media.recherche, pattern), like(Media.url, extension),
                                like(type_alias.label, pattern), theme.exists()))
    return apply_sort(query, Media, Media.nom)


def filtered_media(filtered=True):
    """Médias de la liste filtrée, dans l'ordre : couples (média, pertinence des thématiques demandées)."""
    tags = set(id_args('tag')) if filtered else set()
    excluded_tags = id_args('non_tag') if filtered else set()
    result = []
    for item in g.db.scalars(media_query(filtered).options(selectinload(Media.thematiques))):
        item_tags = {tag.id for tag in item.thematiques}
        if excluded_tags & item_tags:
            continue
        matched = len(tags & item_tags)
        if tags and not matched:
            continue
        result.append((item, {'matched': matched, 'requested': len(tags)}))
    if tags and sort_args() is None:
        result.sort(key=lambda row: -row[1]['matched'])
    return result


def media_value(row):
    item, pertinence = row
    return {**svc.media_dict(item), 'pertinence': pertinence}


@bp.get('/media')
def media_list():
    return paginate(filtered_media(), media_value)


@bp.get('/media/<int:key>/neighbors')
def media_neighbors(key):
    """Médias voisins de `key` dans la liste filtrée (mêmes paramètres que /media)."""
    rows = [item.id for item, _ in filtered_media()]
    if key not in rows:
        return {'found': False, 'previous': None, 'next': None, 'position': None, 'total': len(rows)}
    position = rows.index(key)
    return {'found': True, 'position': position + 1, 'total': len(rows),
            'previous': rows[position - 1] if position > 0 else None,
            'next': rows[position + 1] if position + 1 < len(rows) else None}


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
