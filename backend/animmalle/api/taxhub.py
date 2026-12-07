"""Import de médias depuis TaxHub."""
from flask import Blueprint, g, request, current_app
from marshmallow import ValidationError

from ..schemas import MediaSchema
from .. import services as svc
from .. import taxhub

bp = Blueprint('taxhub', __name__)
MIN_SEARCH_CHARS = 3


@bp.get('/taxhub/taxa')
def taxhub_search():
    term = request.args.get('q', '').strip()[:100]
    return {'items': taxhub.search_taxa(term) if len(term) >= MIN_SEARCH_CHARS else []}


@bp.get('/taxhub/taxa/<int:cd_ref>')
def taxhub_taxon(cd_ref):
    return taxhub.taxon(cd_ref)


@bp.get('/taxhub/taxa/<int:cd_ref>/media')
def taxhub_media(cd_ref):
    return {'items': taxhub.media_list(cd_ref)}


@bp.post('/taxhub/import')
def taxhub_import():
    """Copie un média TaxHub dans la médiathèque et renvoie la fiche créée."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or type(data.get('cd_ref')) is not int or type(data.get('id_media')) is not int:
        raise ValidationError({'id_media': ['cd_ref et id_media requis.']})
    media, file = taxhub.download_media(data['cd_ref'], data['id_media'], current_app.config['MAX_CONTENT_LENGTH'])
    fields = MediaSchema().load(svc.taxhub_fields(media, file.filename, data))
    item = svc.create_media(fields, file)
    result = svc.media_dict(item)
    g.db.commit()
    return result, 201
