"""Droits d'accès : propriété des médias et outils, visibilité et modification des animations."""

from flask import abort, g
from sqlalchemy import and_, delete, or_, select

from ..constants import Statut
from ..models import Animation, Commentaire, Proprietaire
from .common import get


def claim(resource, key):
    """Attribue un média ou un outil qui vient d'être créé au compte connecté.

    Paramètres :
        resource : type de ressource (`RESSOURCE_MEDIA` ou `RESSOURCE_OUTIL`).
        key : identifiant de la ressource.

    Retourne :
        rien.
    """
    g.db.add(Proprietaire(fk_utilisateur_id=g.account.id, ressource=resource, ressource_id=key))
    g.pop('owned', None)


def release(resource, key):
    """Supprime l'attribution d'une ressource (avant sa suppression).

    Paramètres :
        resource : type de ressource.
        key : identifiant de la ressource.

    Retourne :
        rien.
    """
    g.db.execute(delete(Proprietaire).where(Proprietaire.ressource == resource, Proprietaire.ressource_id == key))
    g.pop('owned', None)


def can_edit_resource(resource, key):
    """Indique si l'utilisateur peut modifier la ressource : administrateur, ou animateur sur ses propres créations.

    Paramètres :
        resource : type de ressource.
        key : identifiant de la ressource.

    Retourne :
        True si la modification est permise.
    """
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
    """Exige le droit de modifier la ressource.

    Paramètres :
        resource : type de ressource.
        key : identifiant de la ressource.

    Retourne :
        rien ; erreur 403 sinon.
    """
    if not can_edit_resource(resource, key):
        abort(403, description='Vous ne pouvez modifier que vos propres créations.')


def is_author(item):
    """Indique si le compte connecté est l'auteur de cette animation ou de ce commentaire.

    Le compte rattaché (`fk_auteur_id`) fait foi ; le nom affiché ne sert que pour les lignes historiques
    non encore rattachées (`python -m animmalle.auteurs`), jamais lorsqu'un compte est enregistré.

    Paramètres :
        item : animation ou commentaire.

    Retourne :
        True si l'utilisateur en est l'auteur.
    """
    if item.fk_auteur_id is not None:
        return item.fk_auteur_id == g.account.id
    return (item.auteur if isinstance(item, Commentaire) else item.auteurs) == g.user['name']


def authored_by_me(model):
    """Condition SQL équivalente à `is_author` pour `Animation` ou `Commentaire`.

    Paramètres :
        model : `Animation` ou `Commentaire`.

    Retourne :
        une expression SQLAlchemy utilisable dans un `where`.
    """
    name = model.auteur if model is Commentaire else model.auteurs
    return or_(model.fk_auteur_id == g.account.id, and_(model.fk_auteur_id.is_(None), name == g.user['name']))


def visible_animations():
    """Condition SQL des animations visibles : toutes pour un administrateur, sinon les validées et les siennes.

    Retourne :
        True (administrateur) ou une expression SQLAlchemy utilisable dans un `where`.
    """
    if g.is_admin:
        return True
    return or_(Animation.statut == Statut.VALIDEE, authored_by_me(Animation))


def read_animation(key):
    """Lit une animation en vérifiant le droit de la consulter (validée, ou auteur, ou administrateur).

    Paramètres :
        key : identifiant de l'animation.

    Retourne :
        l'animation ; erreur 404 si absente, 403 si privée.
    """
    item = get(Animation, key)
    if not g.is_admin and item.statut != Statut.VALIDEE and not is_author(item):
        abort(403, description='Animation privée.')
    return item


def edit_animation(item):
    """Exige le droit de modifier l'animation : administrateur, ou auteur tant qu'elle n'est pas validée.

    Paramètres :
        item : animation visée.

    Retourne :
        rien ; erreur 403 sinon.
    """
    if not g.is_admin and (not is_author(item) or item.statut == Statut.VALIDEE):
        abort(403, description='Modification interdite.')
