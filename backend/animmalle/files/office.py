"""Conversion des documents bureautiques avec LibreOffice."""

import shutil
import subprocess

from flask import abort

from .tools import run_tool


def office_to_pdf(source, root, timeout):
    """Convertit un document bureautique en PDF dans `root` avec LibreOffice ; abandonne la requête en cas d'échec.

    Paramètres :
        source : fichier à convertir.
        root : dossier de travail (profil LibreOffice et résultat).
        timeout : délai maximal, en secondes.

    Retourne :
        le chemin du PDF produit.
    """
    return office_convert(source, root, 'pdf', timeout)


def office_convert(source, root, extension, timeout):
    """Convertit un document bureautique au format `extension` dans `root` avec LibreOffice (macros désactivées,
    outil isolé).

    Paramètres :
        source : fichier à convertir.
        root : dossier de travail (profil LibreOffice et résultat).
        extension : format de sortie (ex. `pdf`, `docx`).
        timeout : délai maximal, en secondes.

    Retourne :
        le chemin du fichier produit ; erreur 503 si LibreOffice est absent, 422 si la conversion échoue.
    """
    executable = shutil.which('libreoffice') or shutil.which('soffice')
    if not executable:
        abort(503, description='LibreOffice doit être installé sur le serveur pour cet aperçu.')
    profile = root / 'profile'
    user = profile / 'user'
    user.mkdir(parents=True)
    # Désactiver les macros dans le profil dédié à cette conversion.
    (user / 'registrymodifications.xcu').write_text(
        '<?xml version="1.0"?><oor:items xmlns:oor="http://openoffice.org/2001/registry">'
        '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
        '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>'
        '</item></oor:items>',
        encoding='utf-8',
    )
    try:
        run_tool(
            [
                executable,
                f'-env:UserInstallation={profile.as_uri()}',
                '--headless',
                '--convert-to',
                extension,
                '--outdir',
                str(root),
                str(source),
            ],
            timeout,
            read=[source],
            write=[root],
        )
    except (subprocess.SubprocessError, OSError):
        abort(422, description='La conversion du document a échoué. Utilisez le téléchargement.')
    output = root / f'{source.stem}.{extension}'
    if not output.is_file():
        abort(422, description='Aucun document converti produit. Utilisez le téléchargement.')
    return output
