import io
import unittest
from unittest.mock import patch
from xml.dom.minidom import parseString
from zipfile import ZipFile

from animmalle import kit
from animmalle.kit import QUOTE_CLOSE, QUOTE_OPEN, RichConverter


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
        sequence = {'titre': 'Écouter', 'color': kit.sequence_color(part), 'partie': part,
                    'chips': ['Sensorielle'], 'duree': '10 min', 'medias': [],
                    'blocks': [('description', 'Déroulement', 'Texte')]}
        pictures = kit.Pictures()
        with patch.object(kit.files, 'render', lambda value: f'<p>{value}</p>'):
            odt = kit.build_odt({'titre': 'Démo', 'sequences': [sequence]}, pictures)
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
        self.assertTrue(kit.rail_image(1, '', kit.PRIMARY).startswith(b'\x89PNG'))


class ExportFormatTests(unittest.TestCase):
    def names(self, converted, **options):
        with patch.object(kit, 'convert_odt', side_effect=converted):
            archive = kit.export_kit({'titre': 'Démo', 'sequences': []}, **options)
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
