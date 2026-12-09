"""Pages Markdown éditables et leurs révisions."""

import re
from datetime import UTC, datetime

import markdown
import nh3
from flask import abort
from werkzeug.exceptions import NotFound

from .storage import atomic_write, paths


def render(content):
    """Convertit le Markdown d'une page en HTML nettoyé.

    Paramètres :
        content : texte Markdown.

    Retourne :
        le HTML sûr.
    """
    return nh3.clean(markdown.markdown(content), link_rel='noopener noreferrer')


def page_directory(name):
    """Dossier d'une page, après validation de son nom (aucun chemin n'échappe au dossier des pages).

    Paramètres :
        name : nom de la page (lettres, chiffres, `_` et `-`).

    Retourne :
        le chemin du dossier ; erreur 404 si le nom est invalide.
    """
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}', name):
        abort(404)
    root = paths()['pages']
    candidate = (root / name).resolve()
    if not candidate.is_relative_to(root):
        abort(404)
    return candidate


def read_page(name):
    """Lit la version courante d'une page.

    Paramètres :
        name : nom de la page.

    Retourne :
        {'name', 'contenu' (Markdown), 'html'} ; erreur 404 si la page n'existe pas.
    """
    directory = page_directory(name)
    source = directory / 'current.md'
    if source.is_file() and source.resolve().is_relative_to(directory):
        content = source.read_text(encoding='utf-8')
        return {'name': name, 'contenu': content, 'html': render(content)}
    abort(404, description='Page introuvable.')


def write_page(name, content):
    """Enregistre une page ; l'ancienne version est conservée comme révision datée.

    Paramètres :
        name : nom de la page.
        content : nouveau contenu Markdown.

    Retourne :
        la page enregistrée (voir `read_page`).
    """
    directory = page_directory(name)
    directory.mkdir(parents=True, exist_ok=True)
    try:
        previous = read_page(name)['contenu']
    except NotFound:
        previous = None
    if previous is not None:
        revision = datetime.now(UTC).strftime('rev_%Y_%m_%d_%H%M%S_%f.md')
        (directory / revision).write_text(previous, encoding='utf-8')
    atomic_write(directory / 'current.md', content)
    return read_page(name)
