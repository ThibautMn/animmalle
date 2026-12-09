"""Pictogrammes PNG des termes du thésaurus."""

import os
import shutil

from flask import abort
from werkzeug.exceptions import HTTPException

from .storage import atomic_write, paths

PICTOGRAM_MAX_BYTES = 1024 * 1024
# Images du système, rangées dans le même dossier : jamais le pictogramme d'un terme.
RESERVED_LABELS = frozenset({'favicon', 'user_logo'})


def label_error(label):
    """Contrôle qu'un libellé peut servir de nom de fichier.

    Paramètres :
        label : libellé du terme du thésaurus.

    Retourne :
        le message d'erreur, ou None si le libellé est acceptable.
    """
    if not label or any(ord(char) < 32 or char == '\x7f' for char in label) or '/' in label or '\\' in label:
        return 'Le libellé ne doit contenir ni caractère de contrôle, ni « / », ni « \\ ».'
    if label.startswith('.') or label.casefold() in RESERVED_LABELS:
        return 'Ce libellé est réservé.'
    return None


def pictogram_path(item, must_exist=True):
    """Chemin du PNG d'un terme (nommé d'après son libellé, comme dans l'ancienne version).

    Paramètres :
        item : terme du thésaurus.
        must_exist : si vrai, exige que le fichier existe.

    Retourne :
        le chemin du fichier ; erreur 422 si le libellé est inutilisable, 404 si le fichier manque.
    """
    root = paths()['pictograms'].resolve()
    try:
        source = (root / ((item.label or '') + '.png')).resolve()
    except ValueError:  # octet nul
        abort(422, description='Libellé incompatible avec un nom de fichier.')
    if label_error(item.label) or source.parent != root:
        abort(422, description='Libellé incompatible avec un nom de fichier.')
    if must_exist and not source.is_file():
        abort(404, description='Aucun pictogramme.')
    return source


def has_pictogram(item):
    """Indique si le PNG du terme existe (sans lever d'erreur HTTP).

    Paramètres :
        item : terme du thésaurus.

    Retourne :
        True si le fichier existe.
    """
    try:
        return pictogram_path(item).is_file()
    except (HTTPException, OSError):
        return False


def store_pictogram(item, file):
    """Enregistre le pictogramme d'un terme (PNG de 1 Mo au plus).

    Paramètres :
        item : terme du thésaurus.
        file : fichier téléversé.

    Retourne :
        rien ; erreur 422 si le fichier est trop gros ou n'est pas un PNG.
    """
    target = pictogram_path(item, must_exist=False)
    data = file.stream.read(PICTOGRAM_MAX_BYTES + 1)
    if len(data) > PICTOGRAM_MAX_BYTES:
        abort(422, description='Pictogramme trop volumineux (1 Mo maximum).')
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):
        abort(422, description='Le pictogramme doit être une image PNG.')
    target.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(target, data)


def rename_pictogram(item, old_label, shared=False):
    """Suit le renommage d'un terme (`item.label` porte déjà le nouveau libellé).

    Ne remplace jamais un fichier existant.

    Paramètres :
        item : terme renommé.
        old_label : ancien libellé.
        shared : si vrai, le fichier est copié (un autre terme porte encore l'ancien libellé) au lieu d'être déplacé.

    Retourne :
        rien.
    """
    if item.label == old_label:
        return
    try:
        root = paths()['pictograms'].resolve()
        old = (root / (old_label + '.png')).resolve()
        if label_error(old_label) or old.parent != root or not old.is_file():
            return
        target = pictogram_path(item, must_exist=False)
        if not target.exists():
            (shutil.copyfile if shared else os.rename)(old, target)
    except (HTTPException, OSError, ValueError):
        # pas de pictogramme ou nom invalide : rien à déplacer
        pass
