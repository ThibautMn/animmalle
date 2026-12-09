"""Export des animations (ODT) et fichiers manquants."""

import io
from zipfile import ZipFile

from base import ApiTestCase


class ExportTests(ApiTestCase):
    """Tests de l'export des fiches en kit ZIP."""

    def test_export_missing_files_and_odt_xml(self):
        """Export avec fichier absent et XML de l'ODT bien formé."""
        from animmalle.models import Media

        material = self.mutate('post', '/api/media', self.material_data()).json
        with self.db() as db:
            db.get(Media, material['id']).url = '/outside/nonexistent.pdf'
            db.commit()
        data = self.animation_data()
        data['sequences'][0]['materiel'] = [material['id']]
        item = self.mutate('post', '/api/animations', data).json
        response = self.fetch(f'/api/animations/{item["id"]}/download')
        from xml.etree import ElementTree

        with ZipFile(io.BytesIO(response.data)) as archive:
            names = archive.namelist()
            self.assertFalse([name for name in names if name.endswith('.json')])
            odt = next(name for name in names if name.endswith('.odt'))
            with ZipFile(io.BytesIO(archive.read(odt))) as document:
                ElementTree.fromstring(document.read('content.xml'))
                ElementTree.fromstring(document.read('styles.xml'))
                self.assertEqual(document.infolist()[0].filename, 'mimetype')
                self.assertEqual(document.infolist()[0].compress_type, 0)

    def test_export_includes_outils_in_sequences(self):
        """L'export inclut les outils facilitateurs des séquences."""
        outil = self.mutate(
            'post',
            '/api/outils',
            {
                'nom': 'Un outil <b>',
                'fk_type_outil_id': 7,
                'difficulte_id': 8,
                'description': '<p>desc</p>',
                'variante': '<p>une variante</p>',
                'materiel': '<p>du matériel</p>',
            },
        ).json
        data = self.animation_data()
        data['sequences'][0]['outils'] = [outil['id']]
        item = self.mutate('post', '/api/animations', data).json
        response = self.fetch(f'/api/animations/{item["id"]}/download')
        from xml.etree import ElementTree

        with ZipFile(io.BytesIO(response.data)) as archive:
            odt = next(name for name in archive.namelist() if name.endswith('.odt'))
            with ZipFile(io.BytesIO(archive.read(odt))) as document:
                content = document.read('content.xml').decode()
        ElementTree.fromstring(content)
        for expected in (
            'OUTIL FACILITATEUR',
            'Un outil &lt;b&gt;',
            'VARIANTE',
            'une variante',
            'MATÉRIEL',
            'du matériel',
        ):
            self.assertIn(expected, content)
