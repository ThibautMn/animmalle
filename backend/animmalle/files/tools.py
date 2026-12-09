"""Exécution des outils externes (LibreOffice, ffmpeg, pdftoppm…)."""

import subprocess

from .limits import conversion_slot, tool_timeout
from .sandbox import limits, wrap


def run_tool(args, timeout, read=(), write=(), capture=False):
    """Lance un outil sans entrée, avec délai, isolé (voir `sandbox`) et sous limites de ressources.

    Le délai est plafonné par `backend.conversion_timeout` et par le budget de la requête, et l'outil occupe un
    créneau de conversion (503 si tous sont pris).

    Paramètres :
        args : commande et arguments.
        timeout : délai maximal demandé, en secondes.
        read : chemins que l'outil doit voir en lecture seule.
        write : chemins que l'outil doit voir en écriture.
        capture : si vrai, capture la sortie standard (texte).

    Retourne :
        le `CompletedProcess` de `subprocess.run`.

    Lève :
        subprocess.SubprocessError ou OSError en cas d'échec.
    """
    with conversion_slot():
        delay = tool_timeout(timeout)
        output = subprocess.PIPE if capture else subprocess.DEVNULL
        return subprocess.run(
            wrap(args, read, write),
            check=True,
            timeout=delay,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.DEVNULL,
            text=capture,
            preexec_fn=limits(int(delay) + 1),
        )
