"""Recommandations de configuration issues des chantiers de sécurité (check.py advice)."""

from pathlib import Path
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'installation/lib'))
sys.path.insert(0, str(ROOT / 'backend'))

import check  # noqa: E402

EXAMPLE = ROOT / 'installation/config_principal.example.yaml'


class AdviceTests(unittest.TestCase):
    """Recommandations de configuration de check.advice et détection des clés manquantes."""
    def advice(self, mutate):
        """Calcule les recommandations pour l'exemple de configuration modifié par `mutate` (fonction qui reçoit le dictionnaire YAML) ; renvoie la liste des recommandations."""
        raw = yaml.safe_load(EXAMPLE.read_text(encoding='utf-8'))
        mutate(raw)
        with tempfile.NamedTemporaryFile('w', suffix='.yaml', encoding='utf-8') as handle:
            yaml.safe_dump(raw, handle)
            handle.flush()
            return check.advice(handle.name)

    def test_missing_keys_are_reported_by_path(self):
        """Les clés absentes sont renvoyées sous forme de chemins pointés."""
        self.assertEqual(check.missing_keys({'a': {'b': 1, 'c': 2}, 'd': 3}, {'a': {'b': 1}}), ['a.c', 'd'])

    def test_example_only_warns_about_hardening_choices(self):
        """L'exemple brut ne déclenche que les conseils de durcissement (sandbox, x_for, CSP), pas de clé manquante."""
        notes = self.advice(lambda raw: None)
        text = '\n'.join(notes)
        self.assertIn('backend.sandbox', text)
        self.assertIn('proxy.x_for', text)
        self.assertIn('csp_mode', text)
        self.assertNotIn('absentes du YAML', text)

    def test_hardened_configuration_has_no_advice(self):
        """Une configuration durcie ne produit aucune recommandation."""
        def harden(raw):
            raw['backend']['sandbox'] = 'bwrap'
            raw['proxy']['x_for'] = 1
            raw['nginx']['csp_mode'] = 'enforce'

        self.assertEqual(self.advice(harden), [])

    def test_missing_new_parameter_is_reported(self):
        """Un paramètre de l'exemple retiré du YAML est signalé."""
        notes = self.advice(lambda raw: raw['backend'].pop('session_absolute_hours'))
        self.assertTrue(any('backend.session_absolute_hours' in note for note in notes))


if __name__ == '__main__':
    unittest.main()
