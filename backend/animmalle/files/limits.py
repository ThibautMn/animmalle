"""Limites des traitements lourds : concurrence, durée, caches et transcodages.

Les verrous sont des `flock` sur des fichiers du dossier des vignettes : ils sont partagés entre les processus
Gunicorn et libérés par le système si un processus meurt. Hors requête (tests, scripts), aucune limite ne s'applique.
"""

import contextlib
import fcntl
import os
import subprocess
import time
from contextlib import contextmanager

from flask import abort, current_app, g, has_app_context, has_request_context

from .storage import thumbnail_directory

TRANSCODE_STALE_SECONDS = 1800
DEFAULT_MAX_CONVERSIONS = 2
DEFAULT_MAX_TRANSCODES = 2
DEFAULT_MAX_EXPORT_MB = 512
DEFAULT_CACHE_MAX_MB = 2048
SLOT_WAIT_SECONDS = 2  # attente brève d'un créneau libre avant de répondre 503
CACHE_SUFFIXES = {'.jpg', '.pdf', '.mp4', '.m4a'}
BUSY_MESSAGE = 'Le serveur effectue déjà des conversions ; réessayez dans quelques instants.'


def backend_settings():
    """Section `backend` de la configuration.

    Retourne :
        le dictionnaire de la section, ou un dictionnaire vide hors contexte d'application (tests, scripts).
    """
    return current_app.extensions['settings']['backend'] if has_app_context() else {}


def tool_timeout(requested):
    """Délai d'un outil externe : celui demandé, plafonné par `conversion_timeout` et par le budget de la requête.

    Paramètres :
        requested : délai demandé, en secondes.

    Retourne :
        le délai effectif, en secondes.

    Lève :
        subprocess.TimeoutExpired si le budget est épuisé (les appelants le traitent comme un échec d'outil).
    """
    if not has_app_context():
        return requested
    timeout = min(requested, backend_settings().get('conversion_timeout', requested))
    deadline = g.get('tool_deadline') if has_request_context() else None
    if deadline is not None:
        remaining = deadline - time.monotonic()
        if remaining < 1:
            raise subprocess.TimeoutExpired('outil', 0)
        timeout = min(timeout, remaining)
    return timeout


@contextmanager
def deadline(seconds):
    """Réduit, le temps du bloc, le budget de temps restant à la requête (jamais ne le prolonge).

    Paramètres :
        seconds : durée maximale allouée au bloc.

    Retourne :
        un gestionnaire de contexte (sans effet hors requête).
    """
    if not has_request_context():
        yield
        return
    previous = g.get('tool_deadline')
    new = time.monotonic() + seconds
    g.tool_deadline = new if previous is None else min(previous, new)
    try:
        yield
    finally:
        g.tool_deadline = previous


def remaining_budget(default):
    """Secondes restantes du budget de la requête, plafonnées à `default`.

    Paramètres :
        default : valeur maximale et valeur utilisée hors requête.

    Retourne :
        le nombre de secondes restantes (jamais négatif).
    """
    deadline_value = g.get('tool_deadline') if has_request_context() else None
    if deadline_value is None:
        return default
    return max(0, min(default, deadline_value - time.monotonic()))


def install(app):
    """Fixe, pour chaque requête, un budget global de 80 % du délai Gunicorn pour les outils externes.

    Paramètres :
        app : application Flask qui reçoit le hook `before_request`.

    Retourne :
        rien.
    """
    budget = max(1, int(app.extensions['settings']['gunicorn']['timeout'] * 0.8))

    @app.before_request
    def start_budget():
        """Démarre le budget de temps de la requête courante.

        Retourne :
            rien.
        """
        g.tool_deadline = time.monotonic() + budget


@contextmanager
def conversion_slot():
    """Réserve l'un des créneaux de conversion ; 503 s'ils sont tous occupés après une brève attente.

    Retourne :
        un gestionnaire de contexte qui libère le créneau à la sortie (sans effet hors application).
    """
    if not has_app_context():
        yield
        return
    directory = thumbnail_directory() / 'verrous'
    directory.mkdir(parents=True, exist_ok=True)
    slots = backend_settings().get('max_conversions', DEFAULT_MAX_CONVERSIONS)
    stop = time.monotonic() + SLOT_WAIT_SECONDS
    descriptor = None
    while descriptor is None:
        for number in range(slots):
            candidate = os.open(directory / f'conversion-{number}.lock', os.O_CREAT | os.O_RDWR, 0o600)
            try:
                fcntl.flock(candidate, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                os.close(candidate)
                continue
            descriptor = candidate
            break
        else:
            if time.monotonic() >= stop:
                abort(503, description=BUSY_MESSAGE)
            time.sleep(0.1)
    try:
        yield
    finally:
        os.close(descriptor)  # ferme et libère le verrou


def transcode_running(directory):
    """Nombre de transcodages en arrière-plan en cours (fichiers `.part` non périmés).

    Paramètres :
        directory : dossier de cache des transcodages.

    Retourne :
        le nombre de transcodages actifs.
    """
    now = time.time()
    count = 0
    for part in directory.glob('*.part'):
        with contextlib.suppress(OSError):
            count += now - part.stat().st_mtime < TRANSCODE_STALE_SECONDS
    return count


def ensure_transcode_capacity(directory):
    """Refuse (503) un nouveau transcodage si la limite de transcodages simultanés est atteinte.

    Paramètres :
        directory : dossier de cache des transcodages.

    Retourne :
        rien.
    """
    limit = backend_settings().get('max_transcodes', DEFAULT_MAX_TRANSCODES)
    if transcode_running(directory) >= limit:
        abort(503, description=BUSY_MESSAGE)


def touch(path):
    """Marque un fichier de cache comme récemment utilisé (purge LRU).

    Paramètres :
        path : fichier de cache.

    Retourne :
        rien (erreurs système ignorées).
    """
    with contextlib.suppress(OSError):
        os.utime(path)


def purge_cache(directory, keep=None):
    """Supprime les fichiers de cache les moins récemment utilisés au-delà de `backend.cache_max_mb`.

    Ne touche que les fichiers de résultat (pas les `.part`, verrous ni dossiers de travail) et jamais `keep`.

    Paramètres :
        directory : dossier de cache.
        keep : fichier à ne jamais supprimer (celui qui vient d'être produit).

    Retourne :
        rien.
    """
    limit = backend_settings().get('cache_max_mb', DEFAULT_CACHE_MAX_MB) * 1024 * 1024
    entries = []
    for path in directory.rglob('*'):
        if path.suffix in CACHE_SUFFIXES and path.is_file() and 'animmalle-' not in path.parent.name:
            with contextlib.suppress(OSError):
                stat = path.stat()
                entries.append((stat.st_mtime, stat.st_size, path))
    total = sum(size for _, size, _ in entries)
    for _, size, path in sorted(entries):
        if total <= limit:
            break
        if path != keep:
            with contextlib.suppress(OSError):
                path.unlink()
                total -= size
