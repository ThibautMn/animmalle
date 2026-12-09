"""Bannières de la page d'accueil : images du dossier paths.banners et hauteur de cadrage de chacune."""

import json
import secrets
from pathlib import Path

from flask import current_app
from PIL import Image, UnidentifiedImageError
from werkzeug.utils import secure_filename

from .files import atomic_write

POSITIONS = 'positions.json'
FORMATS = {'JPEG': '.jpg', 'PNG': '.png', 'WEBP': '.webp'}
MIMES = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp'}
MAX_PIXELS = 40_000_000


def banners_dir():
    """Dossier des bannières, fixé par `paths.banners` (résolu par `config.load_settings`).

    Retourne :
        le chemin (`Path`) du dossier.
    """
    return current_app.extensions['settings']['paths']['banners']


def names():
    """Liste les images présentes dans le dossier des bannières.

    Retourne :
        les noms de fichiers triés (liste vide si le dossier n'existe pas).
    """
    directory = banners_dir()
    if not directory.is_dir():
        return []
    return sorted(p.name for p in directory.iterdir() if p.is_file() and p.suffix.lower() in MIMES)


def path_of(name):
    """Chemin d'une bannière existante (aucun nom venant du client n'atteint le disque tel quel).

    Paramètres :
        name : nom de fichier demandé.

    Retourne :
        le chemin du fichier, ou None si aucune bannière ne porte ce nom.
    """
    return banners_dir() / name if name in names() else None


def mime(name):
    """Type MIME d'une bannière d'après son extension.

    Paramètres :
        name : nom de fichier d'une bannière existante.

    Retourne :
        le type MIME (ex. `image/png`).
    """
    return MIMES[Path(name).suffix.lower()]


def _positions():
    """Lit le fichier JSON des hauteurs de cadrage.

    Retourne :
        le dictionnaire {nom : hauteur}, vide si le fichier est absent ou illisible.
    """
    try:
        data = json.loads((banners_dir() / POSITIONS).read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(data):
    """Écrit le fichier JSON des hauteurs de cadrage de façon atomique.

    Paramètres :
        data : dictionnaire {nom : hauteur} à enregistrer.

    Retourne :
        rien.
    """
    atomic_write(banners_dir() / POSITIONS, json.dumps(data, ensure_ascii=False, indent=1))


def position(name):
    """Hauteur du cadrage d'une bannière, en pourcentage (0 = haut de l'image, 100 = bas).

    Paramètres :
        name : nom de la bannière.

    Retourne :
        un entier entre 0 et 100 ; 50 par défaut ou si la valeur stockée est invalide.
    """
    value = _positions().get(name, 50)
    return value if isinstance(value, int) and 0 <= value <= 100 else 50


def listing():
    """Liste les bannières avec leur cadrage.

    Retourne :
        une liste de {'name', 'position'}.
    """
    return [{'name': name, 'position': position(name)} for name in names()]


def set_position(name, value):
    """Enregistre la hauteur de cadrage d'une bannière et purge les entrées des bannières disparues.

    Paramètres :
        name : nom de la bannière.
        value : hauteur en pourcentage (0 à 100).

    Retourne :
        rien.
    """
    data = _positions()
    data[name] = value
    existing = set(names())
    _write({k: v for k, v in data.items() if k in existing})


def remove(name):
    """Supprime le fichier d'une bannière et son cadrage.

    Paramètres :
        name : nom de la bannière (déjà validé par `path_of`).

    Retourne :
        rien.
    """
    (banners_dir() / name).unlink()
    data = _positions()
    if data.pop(name, None) is not None:
        _write(data)


def store(file):
    """Enregistre une image téléversée sous un nom unique après vérification (format, dimensions, intégrité).

    Paramètres :
        file : fichier téléversé (`FileStorage`).

    Retourne :
        le nom attribué, ou None si ce n'est pas une image acceptable.
    """
    try:
        with Image.open(file.stream) as picture:
            suffix = FORMATS.get(picture.format)
            if not suffix or picture.width * picture.height > MAX_PIXELS:
                return None
            picture.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        return None
    stem = secure_filename(Path(file.filename or '').stem)[:60] or 'banniere'
    directory = banners_dir()
    directory.mkdir(parents=True, exist_ok=True)
    file.stream.seek(0)
    for _ in range(20):
        name = f'{stem}_{secrets.token_hex(3)}{suffix}'
        try:
            with open(directory / name, 'xb') as out:
                out.write(file.stream.read())
            return name
        except FileExistsError:
            file.stream.seek(0)
    return None
