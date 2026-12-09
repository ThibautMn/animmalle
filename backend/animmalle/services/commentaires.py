"""Commentaires des animations."""

from datetime import date

from flask import abort, g

from ..models import Commentaire
from .common import get
from .droits import is_author, read_animation


def add_comment(animation, data):
    """Ajoute un commentaire de l'utilisateur connecté à une animation lisible.

    Paramètres :
        animation : animation commentée.
        data : données validées du commentaire (texte).

    Retourne :
        le commentaire créé (sans commit).
    """
    item = Commentaire(
        fk_id_anim_id=animation.id, auteur=g.user['name'], fk_auteur_id=g.account.id, date=date.today(), **data
    )
    g.db.add(item)
    return item


def remove_comment(key, comment_id):
    """Supprime un commentaire : son auteur ou un administrateur seulement.

    Paramètres :
        key : identifiant de l'animation.
        comment_id : identifiant du commentaire.

    Retourne :
        rien ; erreur 404 si le commentaire n'appartient pas à l'animation, 403 si les droits manquent.
    """
    read_animation(key)
    item = get(Commentaire, comment_id)
    if item.fk_id_anim_id != key:
        abort(404)
    if not g.is_admin and not is_author(item):
        abort(403)
    g.db.delete(item)
