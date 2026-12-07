"""Pages Markdown."""

from flask import Blueprint, g
from sqlalchemy import select

from .. import files
from .. import services as svc
from ..auth import require_admin
from ..models import OutilFacilitateur, Thesaurus
from ..notifications import page_changed
from ..schemas import PageSchema
from .params import payload

bp = Blueprint('pages', __name__)


@bp.get('/pages/<name>')
def page(name):
    result = files.read_page(name)
    result['documents'] = [
        svc.outil_dict(item)
        for item in g.db.scalars(
            select(OutilFacilitateur)
            .join(Thesaurus, Thesaurus.id == OutilFacilitateur.fk_type_outil_id)
            .where(Thesaurus.code == name)
            .order_by(OutilFacilitateur.nom)
        )
    ]
    return result


@bp.put('/pages/<name>')
def update_page(name):
    require_admin()
    result = files.write_page(name, payload(PageSchema())['contenu'])
    result['notification'] = page_changed(name)
    return result
