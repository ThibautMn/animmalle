"""Import de médias depuis TaxHub."""

from flask import Blueprint, current_app, g, make_response, request

from .. import services as svc
from .. import taxhub
from ..schemas import MediaSchema, TaxhubImportSchema

bp = Blueprint('taxhub', __name__)


@bp.get('/taxhub/taxa')
def taxhub_search():
    """Recherche de taxons dans TaxHub (3 caractères minimum).

    Paramètres (requête) :
        q : saisie de l'utilisateur.

    Retourne :
        {'items': taxons} (liste vide si la saisie est trop courte).
    """
    term = request.args.get('q', '').strip()[:100]
    return {'items': taxhub.search_taxa(term) if len(term) >= taxhub.MIN_SEARCH_CHARS else []}


@bp.get('/taxhub/taxa/<int:cd_ref>')
def taxhub_taxon(cd_ref):
    """Fiche d'un taxon.

    Paramètres :
        cd_ref : code de référence Taxref (dans l'URL).

    Retourne :
        les informations du taxon.
    """
    return taxhub.taxon(cd_ref)


@bp.get('/taxhub/taxa/<int:cd_ref>/media')
def taxhub_media(cd_ref):
    """Médias TaxHub d'un taxon.

    Paramètres :
        cd_ref : code de référence Taxref (dans l'URL).

    Retourne :
        {'items': médias}.
    """
    return {'items': taxhub.media_list(cd_ref)}


@bp.get('/taxhub/taxa/<int:cd_ref>/media/<int:id_media>/preview')
def taxhub_preview(cd_ref, id_media):
    """Aperçu d'un média TaxHub relayé par l'API : le navigateur ne contacte jamais TaxHub.

    Paramètres :
        cd_ref : code de référence Taxref (dans l'URL).
        id_media : identifiant du média chez TaxHub (dans l'URL).

    Retourne :
        le contenu, avec son type MIME et un cache privé d'une heure.
    """
    content, kind = taxhub.preview_media(cd_ref, id_media, current_app.config['MAX_CONTENT_LENGTH'])
    response = make_response(content)
    response.headers['Content-Type'] = kind
    response.headers['Cache-Control'] = 'private, max-age=3600'
    return response


@bp.post('/taxhub/import')
def taxhub_import():
    """Copie un média TaxHub dans la médiathèque et renvoie la fiche créée.

    Corps JSON : cd_ref, id_media, et facultativement fk_type_mat_id et thematiques.

    Retourne :
        le média créé, code 201.
    """
    data = request.get_json(silent=True)
    TaxhubImportSchema().load(data if isinstance(data, dict) else {})
    media, file = taxhub.download_media(data['cd_ref'], data['id_media'], current_app.config['MAX_CONTENT_LENGTH'])
    fields = MediaSchema().load(svc.taxhub_fields(media, file.filename, data))
    item = svc.create_media(fields, file)
    result = svc.media_dict(item)
    g.db.commit()
    return result, 201
