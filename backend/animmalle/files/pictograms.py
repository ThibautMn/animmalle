"""Pictogrammes PNG des termes du thésaurus."""

import os
import shutil

from flask import abort
from werkzeug.exceptions import HTTPException

from .storage import atomic_write, paths

PICTOGRAM_MAX_BYTES = 1024 * 1024


def pictogram_path(item, must_exist=True):
    """Chemin du PNG d'un terme (nommé d'après son libellé, comme dans l'ancienne version)."""
    root = paths()['pictograms'].resolve()
    source = (root / ((item.label or '') + '.png')).resolve()
    if not item.label or source.parent != root:
        abort(422, description='Libellé incompatible avec un nom de fichier.')
    if must_exist and not source.is_file():
        abort(404, description='Aucun pictogramme.')
    return source


def has_pictogram(item):
    """Vrai si le PNG du terme existe (sans lever d'erreur HTTP)."""
    try:
        return pictogram_path(item).is_file()
    except (HTTPException, OSError):
        return False


def store_pictogram(item, file):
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
    """
    if item.label == old_label:
        return
    try:
        root = paths()['pictograms'].resolve()
        old = (root / (old_label + '.png')).resolve()
        if not old_label or old.parent != root or not old.is_file():
            return
        target = pictogram_path(item, must_exist=False)
        if not target.exists():
            (shutil.copyfile if shared else os.rename)(old, target)
    except (HTTPException, OSError):
        # pas de pictogramme ou nom invalide : rien à déplacer
        pass
