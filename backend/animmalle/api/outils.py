"""Outils facilitateurs."""
from flask import Blueprint, g, request, send_file
from sqlalchemy import select, delete, or_
from sqlalchemy.orm import aliased

from ..auth import require_admin
from ..constants import EVENT_CONSULTATION, EVENT_TELECHARGEMENT, RESSOURCE_OUTIL
from ..models import OutilFacilitateur, Thesaurus, RelOutilSequence
from ..schemas import OutilSchema
from .. import services as svc
from .. import files
from .. import kit
from .. import search as finder
from .params import apply_sort, id_args, like, multipart_data, paginate, payload, search_terms, track, upload_file

bp = Blueprint('outils', __name__)


def outil_query(filtered=True):
    type_alias, difficulty_alias, media_alias = (aliased(Thesaurus) for _ in range(3))
    query = (select(OutilFacilitateur)
             .outerjoin(type_alias, type_alias.id == OutilFacilitateur.fk_type_outil_id)
             .outerjoin(difficulty_alias, difficulty_alias.id == OutilFacilitateur.difficulte_id)
             .outerjoin(media_alias, media_alias.id == OutilFacilitateur.fk_type_mat_outil_id)
             .order_by(OutilFacilitateur.nom, OutilFacilitateur.id))
    types = id_args('type') if filtered else []
    if types:
        query = query.where(OutilFacilitateur.fk_type_outil_id.in_(types))
    excluded_types = id_args('non_type') if filtered else set()
    if excluded_types:
        query = query.where(or_(OutilFacilitateur.fk_type_outil_id.is_(None),
                                OutilFacilitateur.fk_type_outil_id.not_in(excluded_types)))
    difficulties = id_args('difficulte') if filtered else []
    if difficulties:
        query = query.where(OutilFacilitateur.difficulte_id.in_(difficulties))
    excluded_difficulties = id_args('non_difficulte') if filtered else set()
    if excluded_difficulties:
        query = query.where(or_(OutilFacilitateur.difficulte_id.is_(None),
                                OutilFacilitateur.difficulte_id.not_in(excluded_difficulties)))
    for pattern, extension in search_terms():
        query = query.where(or_(
            finder.contains(OutilFacilitateur.recherche, pattern), like(OutilFacilitateur.url, extension),
            like(type_alias.label, pattern), like(difficulty_alias.label, pattern), like(media_alias.label, pattern)))
    return apply_sort(query, OutilFacilitateur, OutilFacilitateur.nom)


def filtered_outils(filtered=True):
    """Outils facilitateurs de la liste filtrée, dans l'ordre (objets non sérialisés)."""
    return list(g.db.scalars(outil_query(filtered)))


@bp.get('/outils')
def outils_list():
    return paginate(filtered_outils(), svc.outil_dict)


@bp.get('/outils/<int:key>/neighbors')
def outil_neighbors(key):
    """Outils voisins de `key` dans la liste filtrée (mêmes paramètres que /outils)."""
    rows = [(item.id, item.nom) for item in filtered_outils()]
    position = next((index for index, row in enumerate(rows) if row[0] == key), None)
    if position is None:
        return {'found': False, 'previous': None, 'next': None, 'position': None, 'total': len(rows)}

    def brief(row):
        return {'id': row[0], 'nom': row[1]} if row else None
    return {'found': True, 'position': position + 1, 'total': len(rows),
            'previous': brief(rows[position - 1] if position > 0 else None),
            'next': brief(rows[position + 1] if position + 1 < len(rows) else None)}


@bp.get('/outils/<int:key>')
def outil(key):
    item = svc.get(OutilFacilitateur, key)
    result = svc.outil_dict(item)
    track(EVENT_CONSULTATION, RESSOURCE_OUTIL, item.id)
    return result


@bp.post('/outils')
def create_outil():
    item = svc.save_outil(multipart_data(OutilSchema()))
    if file := request.files.get('file'):
        item.url = files.store_upload(file)
    svc.claim(RESSOURCE_OUTIL, item.id)
    result = svc.outil_dict(item)
    g.db.commit()
    return result, 201


@bp.put('/outils/<int:key>')
def update_outil(key):
    svc.require_owner(RESSOURCE_OUTIL, key)
    item = svc.save_outil(payload(OutilSchema()), svc.get(OutilFacilitateur, key))
    result = svc.outil_dict(item)
    g.db.commit()
    return result


@bp.delete('/outils/<int:key>')
def remove_outil(key):
    require_admin()
    item = svc.get(OutilFacilitateur, key)
    g.db.execute(delete(RelOutilSequence).where(RelOutilSequence.fk_outil_id == key))
    svc.release(RESSOURCE_OUTIL, key)
    g.db.delete(item)
    g.db.commit()
    # Garder les fichiers : d'autres notices peuvent les référencer.
    return '', 204


@bp.post('/outils/<int:key>/file')
def upload_outil(key):
    svc.require_owner(RESSOURCE_OUTIL, key)
    return svc.outil_dict(upload_file(svc.get(OutilFacilitateur, key)))


@bp.get('/outils/<int:key>/preview')
def preview_outil(key):
    source, mime = files.preview_file(svc.get(OutilFacilitateur, key), native=request.args.get('natif') == '1')
    response = send_file(source, mimetype=mime, download_name='apercu.pdf' if mime == 'application/pdf' else None)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


@bp.get('/outils/<int:key>/thumbnail')
def thumbnail_outil(key):
    response = send_file(files.thumbnail_file(svc.get(OutilFacilitateur, key)), mimetype='image/jpeg')
    response.headers['Cache-Control'] = 'private, max-age=86400'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


@bp.get('/outils/<int:key>/file')
def download_outil(key):
    item = svc.get(OutilFacilitateur, key)
    source = files.media_path(item)
    track(EVENT_TELECHARGEMENT, RESSOURCE_OUTIL, item.id)
    return send_file(source, as_attachment=True, download_name=source.name)


@bp.get('/outils/<int:key>/download')
def export_outil(key):
    item = svc.get(OutilFacilitateur, key)
    archive = kit.export_kit(kit.outil_fiche(item))
    track(EVENT_TELECHARGEMENT, RESSOURCE_OUTIL, item.id)
    return send_file(archive, mimetype='application/zip', as_attachment=True,
                     download_name=kit.safe_name(item.nom, 'outil') + '.zip')
