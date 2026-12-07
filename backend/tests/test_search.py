import unittest

from animmalle import search, taxhub


class TextExtractionTests(unittest.TestCase):
    def test_plain_text_strips_tags_and_entities(self):
        self.assertEqual(search.plain_text('<p>Un&nbsp;<b>loup</b></p><p>deux</p>'), 'Un loup deux')
        self.assertEqual(search.plain_text('a &amp; b'), 'a & b')
        self.assertEqual(search.plain_text(None), '')

    def test_first_lines_keeps_paragraphs_and_truncates(self):
        html = '<p>Un</p><p>Deux</p><p>Trois</p>'
        self.assertEqual(search.first_lines(html, lines=2), 'Un\nDeux')
        self.assertEqual(search.first_lines('mot ' * 50, limit=20), 'mot mot mot mot mot…')
        self.assertEqual(search.first_lines(''), '')


class AccentFoldingTests(unittest.TestCase):
    def test_fold_keeps_length_whereas_taxhub_plain_drops_ligatures(self):
        self.assertEqual(search.fold('Œuf Été'), 'œuf ete')
        self.assertEqual(len(search.fold('Œuf Été')), len('Œuf Été'))
        self.assertEqual(taxhub._plain('Œuf Été'), 'uf ete')


if __name__ == '__main__':
    unittest.main()
