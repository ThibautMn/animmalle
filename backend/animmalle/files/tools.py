"""Exécution des outils externes (LibreOffice, ffmpeg, pdftoppm…)."""

import subprocess


def run_tool(args, timeout):
    """Lance un outil sans entrée ni sortie, avec délai.

    Lève `subprocess.SubprocessError` ou `OSError` en cas d'échec.
    """
    return subprocess.run(
        args,
        check=True,
        timeout=timeout,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
