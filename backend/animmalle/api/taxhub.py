"""Import de médias depuis TaxHub."""
from flask import Blueprint, g, request, current_app
from marshmallow import ValidationError

from ..constants import RESSOURCE_MEDIA
from ..schemas import MediaSchema
from .. import services as svc
from .. import files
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
    nom = (media['titre'] or file.filename.rsplit('.', 1)[0])[:100]
    credit = ' - '.join(part for part in (media['auteur'], media['source'], media['licence']) if part)
    fields = MediaSchema().load({'nom': nom, 'fk_type_mat_id': data.get('fk_type_mat_id'),
                                    'description': f'Crédit : {credit}' if credit else '',
                                    'thematiques': data.get('thematiques', [])})
    item = svc.save_media(fields)
    item.url = files.store_upload(file)
    svc.claim(RESSOURCE_MEDIA, item.id)
    result = svc.media_dict(item)
    g.db.commit()
    return result, 201
