"""Droits d'accès : propriété des médias et outils, visibilité et modification des animations."""

from flask import abort, g
from sqlalchemy import and_, delete, or_, select

from ..constants import Statut
from ..models import Animation, Commentaire, Proprietaire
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


def is_author(item):
    """Le compte connecté est-il l'auteur de cette animation ou de ce commentaire ?

    Le compte rattaché (`fk_auteur_id`) fait foi ; le nom affiché ne sert que pour les lignes historiques
    non encore rattachées (`python -m animmalle.auteurs`), jamais lorsqu'un compte est enregistré.
    """
    if item.fk_auteur_id is not None:
        return item.fk_auteur_id == g.account.id
    return (item.auteur if isinstance(item, Commentaire) else item.auteurs) == g.user['name']


def authored_by_me(model):
    """Condition SQL équivalente à `is_author` pour `Animation` ou `Commentaire`."""
    name = model.auteur if model is Commentaire else model.auteurs
    return or_(model.fk_auteur_id == g.account.id, and_(model.fk_auteur_id.is_(None), name == g.user['name']))


def visible_animations():
    if g.is_admin:
        return True
    return or_(Animation.statut == Statut.VALIDEE, authored_by_me(Animation))


def read_animation(key):
    item = get(Animation, key)
    if not g.is_admin and item.statut != Statut.VALIDEE and not is_author(item):
        abort(403, description='Animation privée.')
    return item


def edit_animation(item):
    if not g.is_admin and (not is_author(item) or item.statut == Statut.VALIDEE):
        abort(403, description='Modification interdite.')
