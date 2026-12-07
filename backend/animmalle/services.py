"""Écritures métier atomiques, sans commit implicite."""
from pathlib import Path
from datetime import date
from uuid import uuid4

from flask import g, abort
from marshmallow import ValidationError
from sqlalchemy import select, delete, or_

from .constants import (REF_APPROCHES, REF_DIFFICULTE, REF_DUREE, REF_MODALITES, REF_THEMATIQUES, REF_TYPE_MAT,
                        REF_TYPE_OUTIL, REF_TYPE_SEQ, RESSOURCE_MEDIA, RESSOURCE_OUTIL, Statut)
from .models import (Animation, Sequence, Media, OutilFacilitateur, Thesaurus, Commentaire,
                     RelAnimSequence, RelAnimTag, RelMediaSequence, RelMediaThematique, RelOutilSequence, Proprietaire)
from .schemas import AnimationSchema, MediaSchema, OutilSchema, SequenceSchema


def get(model, key):
    item = g.db.get(model, key)
    if item is None:
        abort(404, description='Élément introuvable.')
    return item


def claim(resource, key):
    """Attribue un média ou un outil qui vient d'être créé au compte connecté."""
    g.db.add(Proprietaire(fk_utilisateur_id=g.account.id, ressource=resource, ressource_id=key))
    g.pop('owned', None)


def release(resource, key):
    g.db.execute(delete(Proprietaire).where(Proprietaire.ressource == resource, Proprietaire.ressource_id == key))
    g.pop('owned', None)


def can_edit_resource(resource, key):
    """Administrateur, ou animateur sur ses propres créations."""
    if g.is_admin:
        return True
    if g.role == 'visiteur':
        return False
    if 'owned' not in g:
        g.owned = {tuple(row) for row in g.db.execute(
            select(Proprietaire.ressource, Proprietaire.ressource_id).where(Proprietaire.fk_utilisateur_id == g.account.id))}
    return (resource, key) in g.owned


def require_owner(resource, key):
    if not can_edit_resource(resource, key):
        abort(403, description='Vous ne pouvez modifier que vos propres créations.')


def visible_animations():
    if g.is_admin:
        return True
    return or_(Animation.statut == Statut.VALIDEE, Animation.auteurs == g.user['name'])


def read_animation(key):
    item = get(Animation, key)
    if not g.is_admin and item.statut != Statut.VALIDEE and item.auteurs != g.user['name']:
        abort(403, description='Animation privée.')
    return item


def edit_animation(item):
    if not g.is_admin and (item.auteurs != g.user['name'] or item.statut == Statut.VALIDEE):
        abort(403, description='Modification interdite.')


def reference(key, family=None):
    if key is None:
        return
    item = g.db.get(Thesaurus, key)
    if item is None or (family and item.reference not in family):
        raise ValidationError({'references': [f'Référence {key} absente ou de catégorie incorrecte.']})


def replace_links(model, owner_column, owner_id, target_column, ids):
    g.db.execute(delete(model).where(getattr(model, owner_column) == owner_id))
    for key in dict.fromkeys(ids):
        g.db.add(model(**{owner_column: owner_id, target_column: key}))


def orphan_sequence(key):
    if not g.db.scalar(select(RelAnimSequence.id).where(RelAnimSequence.fk_sequence_id == key)):
        g.db.execute(delete(RelMediaSequence).where(RelMediaSequence.fk_sequence_id == key))
        g.db.execute(delete(RelOutilSequence).where(RelOutilSequence.fk_sequence_id == key))
        g.db.execute(delete(Sequence).where(Sequence.id == key))


def save_animation(data, item=None):
    creating = item is None
    if item is not None:
        edit_animation(item)
    if data['statut'] == Statut.VALIDEE and not g.is_admin:
        abort(403, description='Seul un administrateur peut valider une animation.')
    # « Archivée » est posé par un administrateur ; l'auteur peut seulement le conserver.
    if data['statut'] == Statut.ARCHIVEE and not g.is_admin and (creating or item.statut != Statut.ARCHIVEE):
        abort(403, description='Seul un administrateur peut archiver une animation.')
    reference(data['fk_duree_id'], [REF_DUREE])
    for key in data['tags']:
        reference(key)
    sequences = data.pop('sequences')
    tags = data.pop('tags')
    # Valider toutes les appartenances avant la première écriture.
    old_ids = set() if creating else set(g.db.scalars(select(RelAnimSequence.fk_sequence_id).where(RelAnimSequence.fk_anim_id == item.id)))
    submitted_ids = [seq['id'] for seq in sequences if 'id' in seq]
    if len(submitted_ids) != len(set(submitted_ids)) or not set(submitted_ids) <= old_ids:
        raise ValidationError({'sequences': ['Séquence dupliquée ou appartenant à une autre animation.']})
    for seq in sequences:
        for key, family in (('fk_modalite_id', REF_MODALITES),
                            ('fk_approche_id', REF_APPROCHES), ('fk_type_seq_id', REF_TYPE_SEQ)):
            reference(seq[key], [family])
        for key in seq['materiel']:
            if not g.db.get(Media, key):
                raise ValidationError({'materiel': [f'Matériel {key} introuvable.']})
        for key in seq['outils']:
            if not g.db.get(OutilFacilitateur, key):
                raise ValidationError({'outils': [f'Outil {key} introuvable.']})
        if 'id' in seq:
            owners = list(g.db.scalars(select(RelAnimSequence.fk_anim_id).where(RelAnimSequence.fk_sequence_id == seq['id'])))
            if any(owner != item.id for owner in owners):
                raise ValidationError({'sequences': ['Une séquence partagée ne peut être modifiée directement.']})
    if creating:
        item = Animation(id=uuid4().hex, auteurs=g.user['name'])
        g.db.add(item)
    for key, value in data.items():
        setattr(item, key, value)
    item.date_modif = date.today()
    g.db.flush()
    replace_links(RelAnimTag, 'fk_anim_id', item.id, 'fk_thes_id', tags + ([item.fk_duree_id] if item.fk_duree_id else []))
    # L'ordre est porté par les identifiants des relations, comme dans l'historique.
    g.db.execute(delete(RelAnimSequence).where(RelAnimSequence.fk_anim_id == item.id))
    for seq in sequences:
        materials = seq.pop('materiel')
        tools = seq.pop('outils')
        key = seq.pop('id', None)
        obj = get(Sequence, key) if key else Sequence()
        for name, value in seq.items():
            setattr(obj, name, value)
        g.db.add(obj)
        g.db.flush()
        g.db.add(RelAnimSequence(fk_anim_id=item.id, fk_sequence_id=obj.id))
        replace_links(RelMediaSequence, 'fk_sequence_id', obj.id, 'fk_media_id', materials)
        replace_links(RelOutilSequence, 'fk_sequence_id', obj.id, 'fk_outil_id', tools)
    g.db.flush()
    for key in old_ids - set(submitted_ids):
        orphan_sequence(key)
    g.db.expire(item, ['sequences', 'tags'])
    return item


def delete_animation(item):
    edit_animation(item)
    ids = list(g.db.scalars(select(RelAnimSequence.fk_sequence_id).where(RelAnimSequence.fk_anim_id == item.id)))
    for model in (RelAnimTag, RelAnimSequence):
        g.db.execute(delete(model).where(model.fk_anim_id == item.id))
    for key in ids:
        orphan_sequence(key)
    g.db.execute(delete(Commentaire).where(Commentaire.fk_id_anim_id == item.id))
    g.db.delete(item)


def save_media(data, item=None):
    reference(data['fk_type_mat_id'], [REF_TYPE_MAT])
    for key in data['thematiques']:
        reference(key, [REF_THEMATIQUES])
    themes = data.pop('thematiques')
    if item is None:
        item = Media(url='')
        g.db.add(item)
    for key, value in data.items():
        setattr(item, key, value)
    item.date_modif = date.today()
    g.db.flush()
    replace_links(RelMediaThematique, 'fk_media_id', item.id, 'fk_thes_id', themes)
    g.db.flush()
    g.db.expire(item, ['thematiques'])
    return item


def save_outil(data, item=None):
    reference(data['fk_type_outil_id'], [REF_TYPE_OUTIL])
    reference(data['difficulte_id'], [REF_DIFFICULTE])
    reference(data['fk_type_mat_outil_id'], [REF_TYPE_MAT])
    if item is None:
        item = OutilFacilitateur(url='')
        g.db.add(item)
    for key, value in data.items():
        setattr(item, key, value)
    item.date_modif = date.today()
    g.db.flush()
    return item


def animation_dict(item):
    result = AnimationSchema(exclude=['sequences', 'tags']).dump(item)
    result['tags'] = [tag.id for tag in item.tags]
    result['sequences'] = []
    for seq in item.sequences:
        value = SequenceSchema(exclude=['materiel', 'outils']).dump(seq)
        value['materiel'] = [mat.id for mat in seq.materiel]
        value['outils'] = [outil.id for outil in seq.outils]
        result['sequences'].append(value)
    return result


def file_info(result, item):
    result['has_file'] = bool(item.url)
    # Extension seule (jamais le chemin) : le frontend choisit l'icône ou la vignette.
    result['extension'] = Path(item.url).suffix.lower().lstrip('.') if item.url else ''
    return result


def media_dict(item):
    result = file_info(MediaSchema(exclude=['thematiques', 'url']).dump(item), item)
    result['thematiques'] = [tag.id for tag in item.thematiques]
    result['can_edit'] = can_edit_resource(RESSOURCE_MEDIA, item.id)
    return result


def outil_dict(item):
    result = file_info(OutilSchema(exclude=['url']).dump(item), item)
    result['can_edit'] = can_edit_resource(RESSOURCE_OUTIL, item.id)
    return result
