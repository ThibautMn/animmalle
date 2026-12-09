"""Médias et outils facilitateurs : écritures, suppression, fichiers et import TaxHub."""

from flask import g
from sqlalchemy import delete

from .. import files
from ..constants import REF_DIFFICULTE, REF_THEMATIQUES, REF_TYPE_MAT, REF_TYPE_OUTIL, RESSOURCE_MEDIA, RESSOURCE_OUTIL
from ..models import Media, OutilFacilitateur, RelMediaSequence, RelMediaThematique, RelOutilSequence
from .common import apply_fields, reference, replace_links, touch
from .droits import claim, release


def save_media(data, item=None):
    """Crée ou met à jour un média et ses thématiques, après vérification des références du thésaurus.

    Paramètres :
        data : données validées (champs, `thematiques`), modifiées en place.
        item : média à modifier, ou None pour en créer un.

    Retourne :
        le média enregistré.
    """
    reference(data['fk_type_mat_id'], [REF_TYPE_MAT])
    for key in data['thematiques']:
        reference(key, [REF_THEMATIQUES])
    themes = data.pop('thematiques')
    item = apply_fields(Media, data, item, url='')
    replace_links(RelMediaThematique, 'fk_media_id', item.id, 'fk_thes_id', themes)
    g.db.flush()
    g.db.expire(item, ['thematiques'])
    return item


def save_outil(data, item=None):
    """Crée ou met à jour un outil facilitateur, après vérification des références du thésaurus.

    Paramètres :
        data : données validées de l'outil.
        item : outil à modifier, ou None pour en créer un.

    Retourne :
        l'outil enregistré.
    """
    reference(data['fk_type_outil_id'], [REF_TYPE_OUTIL])
    reference(data['difficulte_id'], [REF_DIFFICULTE])
    reference(data['fk_type_mat_outil_id'], [REF_TYPE_MAT])
    return apply_fields(OutilFacilitateur, data, item, url='')


def attach_file(item, file):
    """Enregistre le fichier téléversé d'un média ou d'un outil et date la modification.

    Paramètres :
        item : média ou outil.
        file : fichier téléversé.

    Retourne :
        rien.
    """
    item.url = files.store_upload(file)
    touch(item)


def detach_file(item):
    """Retire le fichier d'une notice ; le fichier stocké est gardé (d'autres notices peuvent le référencer).

    Paramètres :
        item : média ou outil.

    Retourne :
        rien.
    """
    item.url = ''
    touch(item)


def create_media(data, file=None):
    """Crée un média (fichier facultatif) attribué au compte connecté.

    Paramètres :
        data : données validées du média.
        file : fichier téléversé, ou None.

    Retourne :
        le média créé.
    """
    item = save_media(data)
    if file:
        item.url = files.store_upload(file)
    claim(RESSOURCE_MEDIA, item.id)
    return item


def create_outil(data, file=None):
    """Crée un outil (fichier facultatif) attribué au compte connecté.

    Paramètres :
        data : données validées de l'outil.
        file : fichier téléversé, ou None.

    Retourne :
        l'outil créé.
    """
    item = save_outil(data)
    if file:
        item.url = files.store_upload(file)
    claim(RESSOURCE_OUTIL, item.id)
    return item


def delete_media(item):
    """Supprime le média et ses relations ; les fichiers sont gardés (d'autres notices peuvent les référencer).

    Paramètres :
        item : média à supprimer.

    Retourne :
        rien.
    """
    for model in (RelMediaSequence, RelMediaThematique):
        g.db.execute(delete(model).where(model.fk_media_id == item.id))
    release(RESSOURCE_MEDIA, item.id)
    g.db.delete(item)


def delete_outil(item):
    """Supprime l'outil et ses relations ; les fichiers sont gardés.

    Paramètres :
        item : outil à supprimer.

    Retourne :
        rien.
    """
    g.db.execute(delete(RelOutilSequence).where(RelOutilSequence.fk_outil_id == item.id))
    release(RESSOURCE_OUTIL, item.id)
    g.db.delete(item)


def taxhub_fields(info, filename, data):
    """Champs d'un média créé depuis TaxHub : nom, crédit (auteur, source, licence), type et thématiques.

    Paramètres :
        info : métadonnées du média TaxHub (titre, auteur, source, licence).
        filename : nom du fichier d'origine, utilisé si le titre est vide.
        data : choix de l'utilisateur (`fk_type_mat_id`, `thematiques`).

    Retourne :
        un dictionnaire prêt pour `save_media`.
    """
    nom = (info['titre'] or filename.rsplit('.', 1)[0])[:100]
    credit = ' - '.join(part for part in (info['auteur'], info['source'], info['licence']) if part)
    return {
        'nom': nom,
        'fk_type_mat_id': data.get('fk_type_mat_id'),
        'description': f'Crédit : {credit}' if credit else '',
        'thematiques': data.get('thematiques', []),
    }
