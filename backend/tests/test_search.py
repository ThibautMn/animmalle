"""Tests de la recherche générale : extraction de texte, repli des accents, découpage en mots, extraits."""

import unittest

from marshmallow import ValidationError

from animmalle import search, taxhub


class TextExtractionTests(unittest.TestCase):
    """Tests de l'extraction de texte brut."""

    def test_plain_text_strips_tags_and_entities(self):
        """`plain_text` retire les balises et décode les entités."""
        self.assertEqual(search.plain_text('<p>Un&nbsp;<b>loup</b></p><p>deux</p>'), 'Un loup deux')
        self.assertEqual(search.plain_text('a &amp; b'), 'a & b')
        self.assertEqual(search.plain_text(None), '')

    def test_first_lines_keeps_paragraphs_and_truncates(self):
        """`first_lines` garde les paragraphes et tronque."""
        html = '<p>Un</p><p>Deux</p><p>Trois</p>'
        self.assertEqual(search.first_lines(html, lines=2), 'Un\nDeux')
        self.assertEqual(search.first_lines('mot ' * 50, limit=20), 'mot mot mot mot mot…')
        self.assertEqual(search.first_lines(''), '')


class AccentFoldingTests(unittest.TestCase):
    """Tests du repli des accents."""

    def test_fold_keeps_length_whereas_taxhub_plain_drops_ligatures(self):
        """`fold` conserve la longueur alors que `taxhub._plain` supprime les ligatures."""
        self.assertEqual(search.fold('Œuf Été'), 'œuf ete')
        self.assertEqual(len(search.fold('Œuf Été')), len('Œuf Été'))
        self.assertEqual(taxhub._plain('Œuf Été'), 'uf ete')


class SplitTermsTests(unittest.TestCase):
    """Tests du découpage des saisies de recherche."""

    def test_words_are_split_over_several_inputs_without_duplicates(self):
        """Les mots sont séparés sur plusieurs saisies, sans doublon."""
        self.assertEqual(search.split_terms(['loup  Renard', 'LOUP', 'été']), ['loup', 'Renard', 'été'])
        self.assertEqual(search.split_terms(['Eté', 'ete']), ['Eté'])
        self.assertEqual(search.split_terms(['', '   ']), [])

    def test_limits_raise_validation_errors(self):
        """Les limites de longueur et de nombre de mots lèvent une erreur de validation."""
        with self.assertRaisesRegex(ValidationError, '100 caractères'):
            search.split_terms(['x' * 101])
        with self.assertRaisesRegex(ValidationError, '10 mots maximum'):
            search.split_terms([' '.join(f'mot{i}' for i in range(11))])
        self.assertEqual(len(search.split_terms([' '.join(f'mot{i}' for i in range(10))])), 10)

    def test_like_pattern_escapes_wildcards_and_folds(self):
        """Le motif `LIKE` est replié et ses caractères spéciaux échappés."""
        self.assertEqual(search.like_pattern('Été'), '%ete%')
        self.assertEqual(search.like_pattern('100%_\\'), '%100\\%\\_\\\\%')


class AfterStartTests(unittest.TestCase):
    """Tests de `after_start`."""

    def test_removes_the_part_already_displayed(self):
        """La partie déjà affichée est retirée."""
        html = '<p>Un loup passe dans la forêt</p>'
        self.assertEqual(search.after_start(html, 'Un loup passe…'), 'dans la forêt')
        self.assertEqual(search.after_start(html, ''), 'Un loup passe dans la forêt')
        self.assertEqual(search.after_start(html, 'Autre début'), 'Un loup passe dans la forêt')
        self.assertEqual(search.after_start(None, 'x'), '')


class SnippetTests(unittest.TestCase):
    """Tests des extraits de recherche."""

    def test_snippet_surrounds_first_match_and_counts_distinct_words(self):
        """L'extrait entoure la première occurrence et compte les mots distincts."""
        text = 'a ' * 60 + 'Le loup rôde près du renard ' + 'b ' * 60
        extract, count = search.snippet(text, ['LOUP', 'renard', 'ours'])
        self.assertEqual(count, 2)
        self.assertIn('loup', extract)
        self.assertTrue(extract.startswith('…') and extract.endswith('…'))
        self.assertEqual(search.snippet('rien ici', ['loup']), (None, 0))

    def test_snippet_short_text_has_no_ellipsis(self):
        """Un texte court n'a pas de points de suspension."""
        self.assertEqual(search.snippet('Un petit loup', ['loup']), ('Un petit loup', 1))

    def test_build_snippets_ranks_by_matched_words_then_order_and_limits(self):
        """Les extraits sont classés par nombre de mots trouvés puis par ordre, et limités."""
        fields = [
            ('titre', 'seulement loup'),
            ('description', '<p>loup et renard</p>'),
            ('vide', None),
            ('autre', 'rien'),
        ]
        result = search.build_snippets(fields, ['loup', 'renard'])
        self.assertEqual([item['source'] for item in result], ['description', 'titre'])
        self.assertEqual(result[0]['text'], 'loup et renard')
        self.assertEqual(search.build_snippets(fields, []), [])
        many = [(f'champ{i}', 'loup') for i in range(8)]
        self.assertEqual(len(search.build_snippets(many, ['loup'])), search.MAX_SNIPPETS)


if __name__ == '__main__':
    unittest.main()
