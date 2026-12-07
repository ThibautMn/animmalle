"""Droits d'accès : propriété des médias et outils, visibilité et modification des animations."""

from flask import abort, g
from sqlalchemy import delete, or_, select

from ..constants import Statut
from ..models import Animation, Proprietaire
from .common import get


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
        g.owned = {
            tuple(row)
            for row in g.db.execute(
                select(Proprietaire.ressource, Proprietaire.ressource_id).where(
                    Proprietaire.fk_utilisateur_id == g.account.id
                )
            )
        }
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
