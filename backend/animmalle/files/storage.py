"""Stockage des fichiers téléversés et écriture atomique."""

import hashlib
import os
import tempfile
import zipfile
from pathlib import Path

from flask import abort, current_app
from PIL import Image
from werkzeug.utils import secure_filename


def paths():
    """Section `paths` de la configuration (chemins absolus).

    Retourne :
        le dictionnaire des chemins.
    """
    return current_app.extensions['settings']['paths']


def thumbnail_directory():
    # Dossier distinct des originaux, qui ne sont jamais modifiés.
    """Dossier des vignettes et caches, distinct des originaux qui ne sont jamais modifiés.

    Retourne :
        `paths.thumbnails` s'il est configuré, sinon le dossier des envois suffixé de `_vignettes`.
    """
    configured = paths().get('thumbnails')
    return configured or paths()['uploads'].with_name(paths()['uploads'].name + '_vignettes')


def atomic_write(target, data):
    """Écrit `data` (texte UTF-8 ou octets) dans `target` via un fichier temporaire voisin puis `os.replace`.

    Le temporaire est supprimé en cas d'erreur ; `target` n'est jamais vu à moitié écrit.

    Paramètres :
        target : fichier à écrire.
        data : contenu (chaîne ou octets).

    Retourne :
        rien.
    """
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
    """Chemin du fichier d'un média ou d'un outil ; seul le nom de fichier est retenu, jamais un chemin issu du dump.

    Paramètres :
        item : média ou outil portant `url`.

    Retourne :
        le chemin du fichier dans le dossier des envois ; erreur 404 si absent.
    """
    name = Path(item.url).name
    if not name or not item.url:
        abort(404, description='Aucun fichier associé.')
    root = paths()['uploads']
    candidate = (root / name).resolve()
    if candidate.is_relative_to(root) and candidate.is_file():
        return candidate
    abort(404, description='Fichier absent ; les médias historiques doivent être disponibles.')


ISO_BOXES = (b'ftyp', b'moov', b'mdat', b'wide', b'free', b'skip')
ASF_HEADER = bytes.fromhex('3026b2758e66cf11')
OLE_HEADER = bytes.fromhex('d0cf11e0a1b11ae1')
IMAGE_FORMATS = {'jpg': 'JPEG', 'jpeg': 'JPEG', 'png': 'PNG', 'gif': 'GIF', 'webp': 'WEBP'}
OOXML_MAIN = {'docx': 'word/', 'xlsx': 'xl/', 'pptx': 'ppt/'}
ODF_TYPES = {'odt', 'ods', 'odp'}
ISO_EXTENSIONS = {'mp4', 'm4v', 'mov', '3gp', 'm4a'}


def _is_zip_document(path, extension):
    """Vérifie la structure d'un document ZIP (Office Open XML, OpenDocument ou archive).

    Paramètres :
        path : fichier à examiner.
        extension : extension annoncée.

    Retourne :
        True si la structure correspond à l'extension.
    """
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
    except (zipfile.BadZipFile, OSError):
        return False
    if extension in OOXML_MAIN:
        return '[Content_Types].xml' in names and any(name.startswith(OOXML_MAIN[extension]) for name in names)
    return extension not in ODF_TYPES or 'mimetype' in names


def _image_matches(path, extension):
    """Vérifie qu'une image est décodable et de format conforme à son extension.

    Paramètres :
        path : fichier à examiner.
        extension : extension annoncée.

    Retourne :
        True si le format détecté correspond.
    """
    try:
        with Image.open(path) as picture:
            return picture.format == IMAGE_FORMATS[extension]
    except (OSError, ValueError, Image.DecompressionBombError):
        return False


def content_matches(path, extension):
    """Vérifie que le contenu du fichier est cohérent avec son extension (signature, structure ZIP, image décodable).

    Une extension sans règle connue n'est pas contrôlée. Une playlist (`#EXTM3U`…) déguisée en vidéo est refusée.

    Paramètres :
        path : fichier à examiner.
        extension : extension annoncée, en minuscules.

    Retourne :
        True si le contenu est cohérent.
    """
    with open(path, 'rb') as stream:
        head = stream.read(4096)
    if extension == 'pdf':
        return b'%PDF-' in head[:1024]
    if extension in IMAGE_FORMATS:
        return _image_matches(path, extension)
    if extension in OOXML_MAIN or extension in ODF_TYPES or extension == 'zip':
        return _is_zip_document(path, extension)
    if extension in {'doc', 'xls', 'ppt'}:
        return head.startswith(OLE_HEADER)
    if extension == 'rtf':
        return head.startswith(b'{\\rtf')
    if extension in ISO_EXTENSIONS:
        return head[4:8] in ISO_BOXES
    if extension == 'avi':
        return head[:4] == b'RIFF' and head[8:12] == b'AVI '
    if extension in {'wma', 'wmv', 'wmh'}:
        return head.startswith(ASF_HEADER)
    if extension == 'mp3':
        return head.startswith(b'ID3') or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0)
    return True


def store_upload(file):
    """Enregistre un fichier téléversé sous un nom fondé sur son empreinte SHA-256, sans écraser d'existant.

    Paramètres :
        file : fichier téléversé (nom et flux).

    Retourne :
        le nom du fichier stocké ; erreur 422 si l'extension n'est pas autorisée ou si le contenu ne la correspond pas.
    """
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
        if not content_matches(temporary, extension):
            abort(422, description='Le contenu du fichier ne correspond pas à son extension.')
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
