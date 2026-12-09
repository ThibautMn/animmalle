"""Routes techniques : état du service et configuration publique des fichiers."""

from flask import Blueprint, current_app, g
from sqlalchemy import text

from .. import taxhub

bp = Blueprint('system', __name__)


@bp.get('/health')
def health():
    """État du service : vérifie que la base répond.

    Retourne :
        {'status': 'ok'}.
    """
    g.db.execute(text('SELECT 1'))
    return {'status': 'ok'}


@bp.get('/files/config')
def files_config():
    """Extensions de fichier acceptées au téléversement (pour prévenir l'utilisateur avant l'envoi) et activation de
    TaxHub.

    Retourne :
        {'allowed_extensions': liste triée, 'taxhub_enabled': bool}.
    """
    return {
        'allowed_extensions': sorted(current_app.extensions['settings']['backend']['allowed_extensions']),
        'taxhub_enabled': taxhub.enabled(),
    }
