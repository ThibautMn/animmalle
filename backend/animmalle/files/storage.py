"""Stockage des fichiers téléversés et écriture atomique."""

import hashlib
import os
import tempfile
from pathlib import Path

from flask import abort, current_app
from werkzeug.utils import secure_filename


def paths():
    return current_app.extensions['settings']['paths']


def thumbnail_directory():
    # Dossier distinct des originaux, qui ne sont jamais modifiés.
    configured = paths().get('thumbnails')
    return configured or paths()['uploads'].with_name(paths()['uploads'].name + '_vignettes')


def atomic_write(target, data):
    """Écrit `data` (texte UTF-8 ou octets) dans `target` via un fichier temporaire voisin puis `os.replace`.

    Le temporaire est supprimé en cas d'erreur ; `target` n'est jamais vu à moitié écrit."""
    target = Path(target)
    binary = isinstance(data, (bytes, bytearray))
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            'wb' if binary else 'w', encoding=None if binary else 'utf-8', dir=target.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        os.replace(temporary, target)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def media_path(item):
    # Ne jamais interpréter le chemin absolu issu du dump comme un accès libre.
    name = Path(item.url).name
    if not name or not item.url:
        abort(404, description='Aucun fichier associé.')
    root = paths()['uploads']
    candidate = (root / name).resolve()
    if candidate.is_relative_to(root) and candidate.is_file():
        return candidate
    abort(404, description='Fichier absent ; les médias historiques doivent être disponibles.')


def store_upload(file):
    name = secure_filename(file.filename or '')
    extension = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
    if extension not in current_app.extensions['settings']['backend']['allowed_extensions']:
        abort(422, description='Extension de fichier non autorisée.')
    root = paths()['uploads']
    root.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=root, delete=False) as stream:
            temporary = Path(stream.name)
            while chunk := file.stream.read(1024 * 1024):
                digest.update(chunk)
                stream.write(chunk)
        target = root / f'{digest.hexdigest()}_{name[:160]}'
        # lien atomique : aucun écrasement, y compris lors d'uploads concurrents.
        try:
            os.link(temporary, target)
        except FileExistsError:
            pass
        return target.name
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)
