"""Tests des constantes métier (statuts des animations)."""

import unittest

from marshmallow import ValidationError, validate

from animmalle.constants import STATUT_LABELS, Statut


class ConstantsTests(unittest.TestCase):
    """Tests des valeurs stockées des statuts."""

    def test_statut_values_match_stored_integers(self):
        """Les statuts correspondent aux entiers stockés en base."""
        self.assertEqual([int(s) for s in Statut], [1, 2, 3, 4])
        self.assertEqual(Statut.VALIDEE, 1)
        self.assertIn(3, set(Statut))

    def test_labels_cover_every_statut(self):
        """Chaque statut a un libellé."""
        self.assertEqual(set(STATUT_LABELS), set(Statut))
        self.assertEqual(STATUT_LABELS[2], 'À valider')

    def test_one_of_accepts_integers_only_in_range(self):
        """`OneOf` accepte uniquement les statuts valides."""
        check = validate.OneOf(list(Statut))
        self.assertEqual(check(4), 4)
        with self.assertRaises(ValidationError):
            check(5)


if __name__ == '__main__':
    unittest.main()
