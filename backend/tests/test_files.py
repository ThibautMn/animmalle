"""Tests des écritures atomiques et de l'exécution des outils externes."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from animmalle.files import atomic_write, run_tool, storage


class AtomicWriteTest(unittest.TestCase):
    """Tests de `atomic_write`."""

    def test_text_and_bytes_replace_target_without_leftover(self):
        """Texte et octets remplacent la cible sans fichier temporaire résiduel."""
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'fichier.txt'
            atomic_write(target, 'été')
            self.assertEqual(target.read_text(encoding='utf-8'), 'été')
            atomic_write(target, b'\x89PNG')
            self.assertEqual(target.read_bytes(), b'\x89PNG')
            self.assertEqual(os.listdir(directory), ['fichier.txt'])

    def test_failure_keeps_target_and_removes_temporary(self):
        """Un échec conserve la cible intacte et supprime le fichier temporaire."""
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'fichier.txt'
            target.write_text('avant')
            with patch.object(storage.os, 'replace', side_effect=OSError):
                with self.assertRaises(OSError):
                    atomic_write(target, 'après')
            self.assertEqual(target.read_text(), 'avant')
            self.assertEqual(os.listdir(directory), ['fichier.txt'])


class RunToolTest(unittest.TestCase):
    """Tests de `run_tool`."""

    def test_passes_timeout_and_silences_streams(self):
        """Le délai est transmis et les flux d'entrée et de sortie sont neutralisés."""
        with patch('subprocess.run') as run:
            run_tool(['outil', 'x'], 12)
        args, kwargs = run.call_args
        self.assertEqual(args[0], ['outil', 'x'])
        self.assertEqual(kwargs['timeout'], 12)
        self.assertTrue(kwargs['check'])
        for stream in ('stdin', 'stdout', 'stderr'):
            self.assertEqual(kwargs[stream], subprocess.DEVNULL)


if __name__ == '__main__':
    unittest.main()
