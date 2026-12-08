"""Exécution des outils externes (LibreOffice, ffmpeg, pdftoppm…)."""

import subprocess

from .limits import conversion_slot, tool_timeout


def run_tool(args, timeout):
    """Lance un outil sans entrée ni sortie, avec délai.

    Le délai est plafonné par `backend.conversion_timeout` et par le budget de la requête, et l'outil occupe un
    créneau de conversion (503 si tous sont pris). Lève `subprocess.SubprocessError` ou `OSError` en cas d'échec.
    """
    with conversion_slot():
        return subprocess.run(
            args,
            check=True,
            timeout=tool_timeout(timeout),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
