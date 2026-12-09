"""Validateurs réutilisables de animmalle.config."""

import tempfile
import unittest
from pathlib import Path

from animmalle import config


class ValidateursTest(unittest.TestCase):
    """Tests des petits validateurs de la configuration."""

    def test_http_url(self):
        """`_http_url` accepte les adresses HTTP(S) et refuse les autres schémas, identifiants et fragments."""
        self.assertTrue(config._http_url('https://h/chemin?q=1'))
        self.assertFalse(config._http_url('ftp://h'))
        self.assertFalse(config._http_url('http://u@h'))
        self.assertFalse(config._http_url('http://h#f'))
        self.assertFalse(config._http_url(None))
        self.assertFalse(config._http_url('http://h/?q', allow_query=False))

    def test_http_url_origine(self):
        """`_http_url` en mode « origine » refuse chemin et requête."""
        self.assertTrue(config._http_url('http://h:8080/', origin_only=True))
        self.assertFalse(config._http_url('http://h/p', origin_only=True))
        self.assertFalse(config._http_url('http://h/?q', origin_only=True))

    def test_entiers_et_booleens(self):
        """`_is_int` et `_is_bool` sont stricts (les booléens ne sont pas des entiers)."""
        self.assertTrue(config._is_int(5, 1, 10))
        self.assertFalse(config._is_int(True, 0, 10))
        self.assertFalse(config._is_int(11, 1, 10))
        self.assertTrue(config._is_int(100, 1))
        self.assertTrue(config._is_port(65535))
        self.assertFalse(config._is_port(0))
        self.assertTrue(config._is_bool(False))
        self.assertFalse(config._is_bool(0))

    def test_listes_et_lignes(self):
        """`_is_str_list` et `_single_line` valident listes de chaînes et chaînes d'une ligne."""
        self.assertTrue(config._is_str_list([]))
        self.assertFalse(config._is_str_list(['a', 1]))
        self.assertFalse(config._is_str_list('a'))
        self.assertTrue(config._single_line('a b'))
        self.assertFalse(config._single_line('a\nb'))
        self.assertFalse(config._single_line(None))

    def test_yaml_illisible(self):
        """Un YAML absent donne une erreur explicite."""
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, 'absente ou illisible'):
                config._read_yaml(Path(tmp) / 'absent.yaml')

    def test_secrets_faibles_ou_d_exemple(self):
        """Les secrets trop courts ou d'exemple sont refusés."""
        for value in ('court', 'REMPLACER', 'remplacer-moi-vite', 'changeme-1234', 'Exemple-de-mdp', None, 12345678):
            with self.assertRaisesRegex(ValueError, 'postgresql.password'):
                config._check_secret(value, 'postgresql.password')
        config._check_secret('Zq7-vrai-secret', 'postgresql.password')

    def test_mot_de_passe_postgresql(self):
        """Le mot de passe PostgreSQL d'exemple est refusé, un vrai secret est accepté."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'c.yaml'
            base = 'postgresql:\n  host: h\n  port: 5432\n  database: d\n  username: u\n  password: '
            path.write_text(base + 'REMPLACER\n')
            with self.assertRaisesRegex(ValueError, 'postgresql.password'):
                config.load_database_url(path)
            path.write_text(base + 'abc\n')
            with self.assertRaisesRegex(ValueError, 'postgresql.password'):
                config.load_database_url(path)
            path.write_text(base + 'un-vrai-secret\n')
            self.assertEqual(config.load_database_url(path).password, 'un-vrai-secret')


if __name__ == '__main__':
    unittest.main()
