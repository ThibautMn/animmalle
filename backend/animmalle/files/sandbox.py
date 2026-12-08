"""Isolation des outils externes qui lisent des fichiers non fiables (ffmpeg, LibreOffice, pdftoppm).

Les outils tournent sous `bwrap` (bubblewrap) quand il est disponible : pas de réseau, un système de fichiers réduit
à `/usr` et aux quelques fichiers de `/etc` utiles, le fichier source en lecture seule et un seul dossier de travail
en écriture. Le YAML de configuration, les uploads et le reste du disque n'y sont pas visibles. Des limites de
ressources (`RLIMIT_*`) s'appliquent dans tous les cas, avec ou sans `bwrap`.
"""

import os
import resource
import shutil
from pathlib import Path

from flask import current_app, has_app_context

from .limits import backend_settings

SYSTEM_DIRECTORIES = ('/usr', '/bin', '/sbin', '/lib', '/lib32', '/lib64', '/libx32')
SYSTEM_ETC = (
    '/etc/alternatives',
    '/etc/fonts',
    '/etc/ld.so.cache',
    '/etc/localtime',
    '/etc/passwd',
    '/etc/group',
    '/etc/libreoffice',
)
DEFAULT_MEMORY_MB = 4096
MAX_FILE_MB = 2048  # plus gros fichier qu'un outil peut écrire (`RLIMIT_FSIZE`)
_warned = False


def mode():
    return backend_settings().get('sandbox', 'none')  # hors application (scripts, tests unitaires) : aucune isolation


def bwrap_path():
    """Chemin de `bwrap` si l'isolation est demandée et possible ; None sinon (avertissement unique si `auto`)."""
    global _warned
    wanted = mode()
    if wanted == 'none':
        return None
    found = shutil.which('bwrap')
    if not found and not _warned and has_app_context():
        _warned = True
        current_app.logger.warning(
            'bwrap est absent : les convertisseurs tournent sans bac à sable (seulement des limites de ressources).'
        )
    if not found and wanted == 'bwrap':
        raise OSError('bwrap est requis par backend.sandbox mais absent.')
    return found


def limits(cpu_seconds):
    """Fonction `preexec_fn` appliquant les limites de ressources au processus enfant."""
    memory = backend_settings().get('sandbox_memory_mb', DEFAULT_MEMORY_MB) * 1024 * 1024

    def apply():
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 5))
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        size = MAX_FILE_MB * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_FSIZE, (size, size))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    return apply


def wrap(args, read=(), write=()):
    """Commande à lancer : `args`, précédée de `bwrap` et de ses liaisons si l'isolation est active.

    `read` : fichiers ou dossiers visibles en lecture seule ; `write` : dossiers visibles en écriture."""
    executable = bwrap_path()
    if executable is None:
        return list(args)
    command = [executable, '--unshare-all', '--die-with-parent', '--new-session', '--clearenv']
    for directory in SYSTEM_DIRECTORIES:
        path = Path(directory)
        if path.is_symlink():
            command += ['--symlink', os.readlink(path), directory]
        elif path.is_dir():
            command += ['--ro-bind', directory, directory]
    for path in SYSTEM_ETC:
        command += ['--ro-bind-try', path, path]
    command += ['--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp', '--setenv', 'PATH', '/usr/bin:/bin']
    command += ['--setenv', 'HOME', '/tmp', '--setenv', 'LANG', 'C.UTF-8']
    for path in read:
        command += ['--ro-bind', str(path), str(path)]
    for path in write:
        command += ['--bind', str(path), str(path)]
    return command + ['--', *args]
