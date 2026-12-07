import unittest

from marshmallow import ValidationError, validate

from animmalle.constants import STATUT_LABELS, Statut


class ConstantsTests(unittest.TestCase):
    def test_statut_values_match_stored_integers(self):
        self.assertEqual([int(s) for s in Statut], [1, 2, 3, 4])
        self.assertEqual(Statut.VALIDEE, 1)
        self.assertIn(3, set(Statut))

    def test_labels_cover_every_statut(self):
        self.assertEqual(set(STATUT_LABELS), set(Statut))
        self.assertEqual(STATUT_LABELS[2], 'À valider')

    def test_one_of_accepts_integers_only_in_range(self):
        check = validate.OneOf(list(Statut))
        self.assertEqual(check(4), 4)
        with self.assertRaises(ValidationError):
            check(5)


if __name__ == '__main__':
    unittest.main()
