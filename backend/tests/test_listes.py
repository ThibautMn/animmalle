"""Utilitaires des requêtes de liste : voisins, statuts, motifs de recherche, cumuls et mois SQL."""

import unittest
from datetime import date

from marshmallow import ValidationError
from sqlalchemy import column, select
from sqlalchemy.dialects import postgresql, sqlite

from animmalle import search
from animmalle.api.params import neighbors, statut_args
from animmalle.api.stats import cumulative
from animmalle.constants import Statut
from animmalle.db import month_start


class ListUtilityTests(unittest.TestCase):
    """Tests des utilitaires de listes (voisins, statuts, motifs, cumuls, mois)."""

    def test_neighbors(self):
        """`neighbors` renvoie position, précédent et suivant."""
        rows = [(1, 'a'), (2, 'b'), (3, 'c')]
        self.assertEqual(neighbors(rows, 2), {'found': True, 'position': 2, 'total': 3, 'previous': 1, 'next': 3})
        brief = lambda row: {'id': row[0], 'nom': row[1]}  # noqa: E731
        first = neighbors(rows, 1, brief)
        self.assertEqual((first['previous'], first['next']), (None, {'id': 2, 'nom': 'b'}))
        self.assertIsNone(neighbors(rows, 3, brief)['next'])
        self.assertEqual(
            neighbors(rows, 9), {'found': False, 'previous': None, 'next': None, 'position': None, 'total': 3}
        )
        self.assertEqual(neighbors([], 1)['total'], 0)

    def test_statut_args(self):
        """`statut_args` lit les statuts de la requête."""
        from flask import Flask

        app = Flask(__name__)
        with app.test_request_context('/?statut=3&statut=1&non_statut=2'):
            self.assertEqual(statut_args('statut'), {Statut.VALIDEE, Statut.BROUILLON})
            self.assertEqual(statut_args('non_statut'), {Statut(2)})
            self.assertEqual(statut_args('absent'), set())
        for query, message in (('x', 'Entier requis.'), ('0', 'Valeur hors limites.'), ('99', 'Valeur hors limites.')):
            with app.test_request_context('/?non_statut=' + query), self.assertRaises(ValidationError) as caught:
                statut_args('non_statut')
            self.assertEqual(caught.exception.messages, {'non_statut': [message]})

    def test_term_patterns_escape_and_fold(self):
        """Les motifs de recherche sont repliés et échappés."""
        self.assertEqual(
            list(search.term_patterns(['Été  100%', 'été'])), [('%ete%', '%.ete'), ('%100\\%%', '%.100\\%')]
        )
        self.assertEqual(list(search.term_patterns([])), [])
        with self.assertRaises(ValidationError):
            list(search.term_patterns(['x' * 101]))

    def test_cumulative_counts_dates_up_to_each_day(self):
        """`cumulative` compte les éléments modifiés jusqu'à chaque date."""
        modified = [date(2022, 5, 3), None, date(2022, 6, 30), date(2022, 6, 1), date(2023, 1, 1)]
        days = [date(2022, 5, 1), date(2022, 5, 31), date(2022, 6, 30), date(2023, 1, 1)]
        self.assertEqual(cumulative(modified, days), [0, 1, 3, 4])
        self.assertEqual(cumulative([], days), [0, 0, 0, 0])

    def test_month_start_per_dialect(self):
        """`month_start` se compile selon le moteur (PostgreSQL ou SQLite)."""
        query = select(month_start(column('date')))
        self.assertIn("date_trunc('month', date)", str(query.compile(dialect=postgresql.dialect())))
        self.assertIn("strftime('%Y-%m-01', date)", str(query.compile(dialect=sqlite.dialect())))


if __name__ == '__main__':
    unittest.main()
