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
    """Contenu d'une page Markdown et documents (outils) du type d'outil du même nom.

    Paramètres :
        name : nom de la page (dans l'URL).

    Retourne :
        le contenu de la page, avec la clé `documents` (outils sérialisés).
    """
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
    """Enregistre le contenu d'une page (administrateurs uniquement) et prévient les destinataires configurés.

    Paramètres :
        name : nom de la page (dans l'URL).

    Corps JSON : contenu.

    Retourne :
        la page enregistrée, avec l'état de la notification.
    """
    require_admin()
    result = files.write_page(name, payload(PageSchema())['contenu'])
    result['notification'] = page_changed(name)
    return result
