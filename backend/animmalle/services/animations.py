"""Animations et séquences : écritures, suppression, validation et changement d'auteur."""

from uuid import uuid4

from flask import abort, g
from marshmallow import ValidationError
from sqlalchemy import delete, select

from ..constants import REF_APPROCHES, REF_DUREE, REF_MODALITES, REF_TYPE_SEQ, Statut
from ..models import (
    Animation,
    Commentaire,
    Media,
    OutilFacilitateur,
    RelAnimSequence,
    RelAnimTag,
    RelMediaSequence,
    RelOutilSequence,
    Sequence,
)
from .common import get, reference, replace_links, touch
from .droits import edit_animation


def orphan_sequence(key):
    """Supprime une séquence (et ses liens médias/outils) si plus aucune animation ne l'utilise.

    Paramètres :
        key : identifiant de la séquence.

    Retourne :
        rien.
    """
    if not g.db.scalar(select(RelAnimSequence.id).where(RelAnimSequence.fk_sequence_id == key)):
        g.db.execute(delete(RelMediaSequence).where(RelMediaSequence.fk_sequence_id == key))
        g.db.execute(delete(RelOutilSequence).where(RelOutilSequence.fk_sequence_id == key))
        g.db.execute(delete(Sequence).where(Sequence.id == key))


def _check_status_rights(data, item):
    """Vérifie que l'utilisateur a le droit de poser le statut demandé (validation et archivage réservés aux
    administrateurs).

    Paramètres :
        data : données validées de l'animation (clé `statut`).
        item : animation existante, ou None à la création.

    Retourne :
        rien ; erreur 403 si le statut n'est pas permis.
    """
    if data['statut'] == Statut.VALIDEE and not g.is_admin:
        abort(403, description='Seul un administrateur peut valider une animation.')
    # « Archivée » est posé par un administrateur ; l'auteur peut seulement le conserver.
    if data['statut'] == Statut.ARCHIVEE and not g.is_admin and (item is None or item.statut != Statut.ARCHIVEE):
        abort(403, description='Seul un administrateur peut archiver une animation.')


def _validate_animation_refs(data, sequences, item):
    """Toutes les vérifications avant la première écriture : références du thésaurus, médias, outils, séquences.

    Paramètres :
        data : données validées de l'animation.
        sequences : séquences soumises.
        item : animation existante, ou None à la création.

    Retourne :
        le couple (identifiants des séquences actuelles, identifiants des séquences soumises).

    Lève :
        ValidationError si une référence est absente, une séquence dupliquée ou partagée avec une autre animation.
    """
    reference(data['fk_duree_id'], [REF_DUREE])
    for key in data['tags']:
        reference(key)
    old_ids = (
        set()
        if item is None
        else set(g.db.scalars(select(RelAnimSequence.fk_sequence_id).where(RelAnimSequence.fk_anim_id == item.id)))
    )
    submitted_ids = [seq['id'] for seq in sequences if 'id' in seq]
    if len(submitted_ids) != len(set(submitted_ids)) or not set(submitted_ids) <= old_ids:
        raise ValidationError({'sequences': ['Séquence dupliquée ou appartenant à une autre animation.']})
    for seq in sequences:
        for key, family in (
            ('fk_modalite_id', REF_MODALITES),
            ('fk_approche_id', REF_APPROCHES),
            ('fk_type_seq_id', REF_TYPE_SEQ),
        ):
            reference(seq[key], [family])
        for key in seq['materiel']:
            if not g.db.get(Media, key):
                raise ValidationError({'materiel': [f'Matériel {key} introuvable.']})
        for key in seq['outils']:
            if not g.db.get(OutilFacilitateur, key):
                raise ValidationError({'outils': [f'Outil {key} introuvable.']})
        if 'id' in seq:
            owners = list(
                g.db.scalars(select(RelAnimSequence.fk_anim_id).where(RelAnimSequence.fk_sequence_id == seq['id']))
            )
            if any(owner != item.id for owner in owners):
                raise ValidationError({'sequences': ['Une séquence partagée ne peut être modifiée directement.']})
    return old_ids, submitted_ids


def _write_sequences(item, sequences):
    # L'ordre est porté par les identifiants des relations, comme dans l'historique.
    """Réécrit les séquences d'une animation, avec leurs médias et outils, dans l'ordre soumis.

    Paramètres :
        item : animation concernée.
        sequences : séquences validées (modifiées en place : `materiel`, `outils` et `id` sont retirés).

    Retourne :
        rien.
    """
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


def save_animation(data, item=None):
    """Crée ou met à jour une animation avec ses étiquettes et ses séquences ; supprime les séquences devenues
    orphelines.

    Paramètres :
        data : données validées (champs, `tags`, `sequences`), consommées par la fonction.
        item : animation à modifier, ou None pour en créer une attribuée au compte connecté.

    Retourne :
        l'animation enregistrée (sans commit : la route valide la transaction).
    """
    if item is not None:
        edit_animation(item)
    _check_status_rights(data, item)
    # `tags` et `sequences` sont lus par la validation avant d'être retirés de `data`.
    old_ids, submitted_ids = _validate_animation_refs(data, data['sequences'], item)
    sequences = data.pop('sequences')
    tags = data.pop('tags')
    if item is None:
        item = Animation(id=uuid4().hex, auteurs=g.user['name'], fk_auteur_id=g.account.id)
        g.db.add(item)
    for key, value in data.items():
        setattr(item, key, value)
    touch(item)
    g.db.flush()
    replace_links(
        RelAnimTag, 'fk_anim_id', item.id, 'fk_thes_id', tags + ([item.fk_duree_id] if item.fk_duree_id else [])
    )
    _write_sequences(item, sequences)
    g.db.flush()
    for key in old_ids - set(submitted_ids):
        orphan_sequence(key)
    g.db.expire(item, ['sequences', 'tags'])
    return item


def delete_animation(item):
    """Supprime une animation, ses relations, ses commentaires et ses séquences devenues orphelines.

    Paramètres :
        item : animation à supprimer (droits d'édition vérifiés ici).

    Retourne :
        rien.
    """
    edit_animation(item)
    ids = list(g.db.scalars(select(RelAnimSequence.fk_sequence_id).where(RelAnimSequence.fk_anim_id == item.id)))
    for model in (RelAnimTag, RelAnimSequence):
        g.db.execute(delete(model).where(model.fk_anim_id == item.id))
    for key in ids:
        orphan_sequence(key)
    g.db.execute(delete(Commentaire).where(Commentaire.fk_id_anim_id == item.id))
    g.db.delete(item)


def validate_animation(item):
    """Passe l'animation à « Validée » (droit administrateur vérifié par la route).

    Paramètres :
        item : animation à valider.

    Retourne :
        rien.
    """
    item.statut = Statut.VALIDEE
    touch(item)


def change_author(item, account):
    """Attribue l'animation à un compte existant (rattachement et nom affiché).

    Paramètres :
        item : animation concernée.
        account : nouveau compte auteur.

    Retourne :
        rien.
    """
    item.fk_auteur_id = account.id
    item.auteurs = account.nom
    touch(item)
