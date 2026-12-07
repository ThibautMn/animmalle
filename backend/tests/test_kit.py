import io
import unittest
from unittest.mock import patch
from xml.dom.minidom import parseString
from zipfile import ZipFile

from animmalle import kit
from animmalle.kit import archive as kit_archive
from animmalle.kit import fiches, images, odf, styles
from animmalle.kit.archive import safe_name, unique_name
from animmalle.kit.odf import QUOTE_CLOSE, QUOTE_OPEN, RichConverter


def convert(html):
    converter = RichConverter()
    converter.feed(html)
    converter.close()
    return converter.result()


class CitationTests(unittest.TestCase):
    def test_quotes_wrap_whole_blockquote(self):
        xml = convert('<p>Avant</p><blockquote><p>Un</p><p>Deux</p></blockquote><p>Après</p>')
        self.assertEqual(xml.count(QUOTE_OPEN), 1)
        self.assertEqual(xml.count(QUOTE_CLOSE), 1)
        self.assertIn(f'<text:p text:style-name="Citation">{QUOTE_OPEN}Un</text:p>', xml)
        self.assertIn(f'<text:p text:style-name="Citation">Deux{QUOTE_CLOSE}</text:p>', xml)
        self.assertIn('<text:p text:style-name="Corps">Après</text:p>', xml)

    def test_empty_blockquote_has_no_quotes(self):
        xml = convert('<blockquote></blockquote><p>x</p>')
        self.assertNotIn('Guillemet', xml)
        self.assertEqual(xml, '<text:p text:style-name="Corps">x</text:p>')


class SequenceLayoutTests(unittest.TestCase):
    def test_part_is_written_in_the_sequence_band(self):
        part = 'Développement optionnel'
        sequence = {
            'titre': 'Écouter',
            'color': styles.sequence_color(part),
            'partie': part,
            'chips': ['Sensorielle'],
            'duree': '10 min',
            'medias': [],
            'blocks': [('description', 'Déroulement', 'Texte')],
        }
        builder = images.OdtBuilder()
        with patch.object(odf.files, 'render', lambda value: f'<p>{value}</p>'):
            odt = odf.build_odt({'titre': 'Démo', 'sequences': [sequence]}, builder)
        with ZipFile(io.BytesIO(odt)) as archive:
            content = archive.read('content.xml').decode()
            bands = [name for name in archive.namelist() if name.startswith('Pictures/r')]
        parseString(content)
        self.assertEqual(len(bands), 1)
        self.assertIn('table:style-name="TSequence"', content)
        # Le nom de la partie n'apparaît que comme texte de remplacement de la bande.
        self.assertEqual(content.count(part), 1)
        self.assertIn(f'<svg:title>1. {part}</svg:title>', content)

    def test_band_without_part(self):
        self.assertTrue(images.rail_image(1, '', styles.PRIMARY).startswith(b'\x89PNG'))


class DocumentTests(unittest.TestCase):
    def build(self, fiche):
        with patch.object(odf.files, 'render', lambda value: f'<p>{value}</p>'):
            odt = odf.build_odt(fiche, images.OdtBuilder())
        with ZipFile(io.BytesIO(odt)) as archive:
            self.assertEqual(archive.namelist()[0], 'mimetype')
            return parseString(archive.read('content.xml')).documentElement.toxml(), archive.read('styles.xml')

    def test_content_is_well_formed_with_expected_sections(self):
        fiche = {
            'titre': 'Démo & <essai>',
            'meta': 'Publiée',
            'facts': [('Durée', '1 h')],
            'tag_groups': [],
            'sequences': [],
            'blocks': [('description', 'Description', 'Texte'), ('objectifs', 'Objectifs', '')],
            'medias': [('Son.mp3', None)],
        }
        content, styles_xml = self.build(fiche)
        parseString(styles_xml)
        self.assertIn('Démo &amp; &lt;essai&gt;', content)
        self.assertIn('table:style-name="TFaits"', content)
        self.assertIn('DESCRIPTION', content)
        self.assertNotIn('OBJECTIFS', content)  # bloc vide : omis
        self.assertIn('MÉDIAS', content)

    def test_table_names_restart_with_each_document(self):
        fiche = {'titre': 'Démo', 'blocks': [('description', 'Description', 'Texte')]}
        first, _ = self.build(fiche)
        second, _ = self.build(fiche)
        self.assertIn('table:name="Bloc1"', first)
        self.assertEqual(first, second)


class FicheTests(unittest.TestCase):
    def test_format_minutes(self):
        self.assertEqual(
            [fiches.format_minutes(value) for value in (None, 0, 45, 60, 90)], ['', '', '45 min', '1 h', '1 h 30']
        )

    def test_unique_name_and_safe_name(self):
        taken = set()
        self.assertEqual(kit_archive.unique_name('a.png', taken), 'a.png')
        self.assertEqual(kit_archive.unique_name('A.png', taken), 'A (2).png')
        self.assertEqual(kit.safe_name('a/b:c?', 'x'), 'a b c')
        self.assertEqual(kit.safe_name('', 'x'), 'x')

    def test_bold_font_is_cached(self):
        self.assertIs(images.bold_font(20), images.bold_font(20))


class ExportFormatTests(unittest.TestCase):
    def names(self, converted, **options):
        with patch.object(kit_archive, 'convert_odt', side_effect=converted):
            archive = kit_archive.export_kit({'titre': 'Démo', 'sequences': []}, **options)
        with ZipFile(archive) as content:
            return content.namelist()

    def test_requested_conversions_are_added(self):
        names = self.names(lambda odt, extension: extension.encode(), formats=('docx', 'pdf'))
        self.assertEqual(names, ['Démo.odt', 'Démo.docx', 'Démo.pdf'])

    def test_failed_conversion_is_omitted(self):
        names = self.names(lambda odt, extension: None if extension == 'docx' else b'pdf', formats=('docx', 'pdf'))
        self.assertEqual(names, ['Démo.odt', 'Démo.pdf'])


if __name__ == '__main__':
    unittest.main()


class UtilitairesTests(unittest.TestCase):
    def test_format_minutes(self):
        self.assertEqual([fiches.format_minutes(m) for m in (None, 0, -5, '10', 1.5)], [''] * 5)
        self.assertEqual(fiches.format_minutes(45), '45 min')
        self.assertEqual(fiches.format_minutes(60), '1 h')
        self.assertEqual(fiches.format_minutes(65), '1 h 05')
        self.assertEqual(fiches.format_minutes(150), '2 h 30')

    def test_safe_name_removes_forbidden_characters(self):
        self.assertEqual(safe_name('Loup/Renard: "jeu"?', 'x'), 'Loup Renard jeu')
        self.assertEqual(safe_name(' ..  ', 'repli'), 'repli')
        self.assertEqual(safe_name(None, 'repli'), 'repli')
        self.assertEqual(len(safe_name('a' * 300, 'x')), 120)

    def test_unique_name_numbers_duplicates_case_insensitively(self):
        taken = set()
        self.assertEqual(unique_name('Fiche.pdf', taken), 'Fiche.pdf')
        self.assertEqual(unique_name('fiche.PDF', taken), 'fiche (2).PDF')
        self.assertEqual(unique_name('Fiche.pdf', taken), 'Fiche (3).pdf')
        self.assertEqual(unique_name('Notes', taken), 'Notes')
        self.assertEqual(unique_name('Notes', taken), 'Notes (2)')

    def test_mix_blends_with_white_or_given_base(self):
        self.assertEqual(styles.mix('#000000', 1), '#000000')
        self.assertEqual(styles.mix('#000000', 0), '#ffffff')
        self.assertEqual(styles.mix('#ed8b00', 0.5), '#f6c580')
        self.assertEqual(styles.mix('#ffffff', 0.5, base=(0, 0, 0)), '#808080')

    def test_sequence_color_by_part_name(self):
        self.assertEqual(styles.sequence_color('Introduction'), styles.SEQUENCE_COLORS['intro'])
        self.assertEqual(styles.sequence_color('Développement optionnel'), styles.SEQUENCE_COLORS['developpement'])
        self.assertEqual(styles.sequence_color('Conclusion'), styles.SEQUENCE_COLORS['conclu'])
        self.assertEqual(styles.sequence_color('Autre'), styles.PRIMARY)
        self.assertEqual(styles.sequence_color(None), styles.PRIMARY)
