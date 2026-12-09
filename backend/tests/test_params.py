"""Aides de lecture des requêtes (animmalle.api.params) hors des routes."""

import unittest

from flask import Flask
from marshmallow import ValidationError

from animmalle.api import params


class ParamsTests(unittest.TestCase):
    """Tests des aides de lecture des requêtes."""

    def setUp(self):
        """Crée une application Flask minimale pour simuler des requêtes.

        Retourne :
            rien.
        """
        self.app = Flask(__name__)

    def args(self, query):
        """Contexte de requête simulée avec une chaîne de requête.

        Paramètres :
            query : chaîne de requête (sans le « ? »).

        Retourne :
            le contexte de requête, à utiliser avec `with`.
        """
        return self.app.test_request_context('/?' + query)

    def test_integer_arg_default_and_bounds(self):
        """Entier par défaut et bornes de `integer_arg`."""
        with self.args(''):
            self.assertEqual(params.integer_arg('page', 1), 1)
        with self.args('page=7'):
            self.assertEqual(params.integer_arg('page', 1), 7)
        with self.args('page=abc'), self.assertRaisesRegex(ValidationError, 'Entier requis'):
            params.integer_arg('page', 1)
        with self.args('page=0'), self.assertRaisesRegex(ValidationError, 'hors limites'):
            params.integer_arg('page', 1)
        with self.args('page_size=201'), self.assertRaisesRegex(ValidationError, 'hors limites'):
            params.integer_arg('page_size', 50, maximum=200)

    def test_page_args(self):
        """Page et taille de page."""
        with self.args('page=2&page_size=10'):
            self.assertEqual(params.page_args(50, 200), (2, 10))
        with self.args(''):
            self.assertEqual(params.page_args(50, 200), (1, 50))

    def test_sort_args(self):
        """Tri demandé."""
        with self.args(''):
            self.assertIsNone(params.sort_args())
        with self.args('tri=nom'):
            self.assertEqual(params.sort_args(), ('nom', False))
        with self.args('tri=date'):
            self.assertEqual(params.sort_args(), ('date', True))
        with self.args('tri=date&ordre=asc'):
            self.assertEqual(params.sort_args(), ('date', False))
        with self.args('tri=autre'), self.assertRaises(ValidationError):
            params.sort_args()
        with self.args('tri=nom&ordre=haut'), self.assertRaises(ValidationError):
            params.sort_args()

    def test_id_args(self):
        """Identifiants répétés, sans doublon."""
        with self.args('tag=3&tag=3&tag=5'):
            self.assertEqual(params.id_args('tag'), {3, 5})
        with self.args(''):
            self.assertEqual(params.id_args('tag'), set())
        for bad in ('tag=0', 'tag=-1', 'tag=x'):
            with self.args(bad), self.assertRaisesRegex(ValidationError, 'positif'):
                params.id_args('tag')

    def test_statut_args(self):
        """Statuts demandés."""
        with self.args('statut=1&statut=3'):
            self.assertEqual(params.statut_args('statut'), {1, 3})
        with self.args(''):
            self.assertEqual(params.statut_args('statut'), set())
        with self.args('statut=x'), self.assertRaisesRegex(ValidationError, 'Entier requis'):
            params.statut_args('statut')
        with self.args('non_statut=9'), self.assertRaisesRegex(ValidationError, 'hors limites'):
            params.statut_args('non_statut')

    def test_neighbors(self):
        """Voisins dans une liste."""
        rows = [(1, 'a'), (2, 'b'), (3, 'c')]
        self.assertEqual(
            params.neighbors(rows, 2, brief=lambda row: row[1]),
            {'found': True, 'position': 2, 'total': 3, 'previous': 'a', 'next': 'c'},
        )
        self.assertEqual(params.neighbors(rows, 1)['previous'], None)
        self.assertEqual(params.neighbors(rows, 3)['next'], None)
        self.assertEqual(
            params.neighbors(rows, 9), {'found': False, 'previous': None, 'next': None, 'position': None, 'total': 3}
        )


if __name__ == '__main__':
    unittest.main()
