"""Outils facilitateurs."""

from flask import Blueprint, g, request
from sqlalchemy import or_, select
from sqlalchemy.orm import aliased

from .. import kit
from .. import search as finder
from .. import services as svc
from ..auth import require_admin
from ..constants import EVENT_CONSULTATION, RESSOURCE_OUTIL
from ..models import OutilFacilitateur, Thesaurus
from ..schemas import OutilSchema
from ..search import like
from .delivery import send_kit, send_original, send_preview, send_thumbnail
from .params import apply_sort, filter_reference, multipart_data, neighbors, paginate_query, payload, track, upload_file

bp = Blueprint('outils', __name__)


def outil_query(filtered=True):
    """Outils facilitateurs filtrés (types, difficultés, recherche texte) et triés, en SQL."""
    type_alias, difficulty_alias, media_alias = (aliased(Thesaurus) for _ in range(3))
    query = (
        select(OutilFacilitateur)
        .outerjoin(type_alias, type_alias.id == OutilFacilitateur.fk_type_outil_id)
        .outerjoin(difficulty_alias, difficulty_alias.id == OutilFacilitateur.difficulte_id)
        .outerjoin(media_alias, media_alias.id == OutilFacilitateur.fk_type_mat_outil_id)
        .order_by(OutilFacilitateur.nom, OutilFacilitateur.id)
    )
    query = filter_reference(query, OutilFacilitateur.fk_type_outil_id, 'type', 'non_type', filtered)
    query = filter_reference(query, OutilFacilitateur.difficulte_id, 'difficulte', 'non_difficulte', filtered)
    for pattern, extension in finder.term_patterns(request.args.getlist('q')):
        query = query.where(
            or_(
                finder.contains(OutilFacilitateur.recherche, pattern),
                like(OutilFacilitateur.url, extension),
                like(type_alias.label, pattern),
                like(difficulty_alias.label, pattern),
                like(media_alias.label, pattern),
            )
        )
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
    item = svc.create_outil(multipart_data(OutilSchema()), request.files.get('file'))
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
    svc.delete_outil(svc.get(OutilFacilitateur, key))
    g.db.commit()
    return '', 204


@bp.post('/outils/<int:key>/file')
def upload_outil(key):
    svc.require_owner(RESSOURCE_OUTIL, key)
    return svc.outil_dict(upload_file(svc.get(OutilFacilitateur, key)))


@bp.delete('/outils/<int:key>/file')
def detach_outil_file(key):
    svc.require_owner(RESSOURCE_OUTIL, key)
    item = svc.get(OutilFacilitateur, key)
    svc.detach_file(item)
    item.fk_type_mat_outil_id = None
    result = svc.outil_dict(item)
    g.db.commit()
    return result


@bp.get('/outils/<int:key>/preview')
def preview_outil(key):
    return send_preview(svc.get(OutilFacilitateur, key))


@bp.get('/outils/<int:key>/thumbnail')
def thumbnail_outil(key):
    return send_thumbnail(svc.get(OutilFacilitateur, key))


@bp.get('/outils/<int:key>/file')
def download_outil(key):
    return send_original(svc.get(OutilFacilitateur, key), RESSOURCE_OUTIL)


@bp.get('/outils/<int:key>/download')
def export_outil(key):
    item = svc.get(OutilFacilitateur, key)
    return send_kit(item, kit.outil_fiche(item), item.nom, 'outil', RESSOURCE_OUTIL)
