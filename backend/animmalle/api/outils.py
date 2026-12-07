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
from ..search import like
from .params import apply_sort, filter_reference, multipart_data, neighbors, paginate_query, payload, track, upload_file

bp = Blueprint('outils', __name__)


def outil_query(filtered=True):
    """Outils facilitateurs filtrés (types, difficultés, recherche texte) et triés, en SQL."""
    type_alias, difficulty_alias, media_alias = (aliased(Thesaurus) for _ in range(3))
    query = (select(OutilFacilitateur)
             .outerjoin(type_alias, type_alias.id == OutilFacilitateur.fk_type_outil_id)
             .outerjoin(difficulty_alias, difficulty_alias.id == OutilFacilitateur.difficulte_id)
             .outerjoin(media_alias, media_alias.id == OutilFacilitateur.fk_type_mat_outil_id)
             .order_by(OutilFacilitateur.nom, OutilFacilitateur.id))
    query = filter_reference(query, OutilFacilitateur.fk_type_outil_id, 'type', 'non_type', filtered)
    query = filter_reference(query, OutilFacilitateur.difficulte_id, 'difficulte', 'non_difficulte', filtered)
    for pattern, extension in finder.term_patterns(request.args.getlist('q')):
        query = query.where(or_(
            finder.contains(OutilFacilitateur.recherche, pattern), like(OutilFacilitateur.url, extension),
            like(type_alias.label, pattern), like(difficulty_alias.label, pattern), like(media_alias.label, pattern)))
    return apply_sort(query, OutilFacilitateur, OutilFacilitateur.nom)


@bp.get('/outils')
def outils_list():
    return paginate_query(outil_query(), lambda row: svc.outil_dict(row[0]))


@bp.get('/outils/<int:key>/neighbors')
def outil_neighbors(key):
    """Outils voisins de `key` dans la liste filtrée (mêmes paramètres que /outils)."""
    rows = g.db.execute(outil_query().with_only_columns(OutilFacilitateur.id, OutilFacilitateur.nom)).all()
    return neighbors(rows, key, lambda row: {'id': row[0], 'nom': row[1]})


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
