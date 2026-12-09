"""Pages éditoriales et bannières."""

import copy
import io
from pathlib import Path

import yaml
from base import ROOT, ApiTestCase

from animmalle.config import load_settings


class PagesBannersTests(ApiTestCase):
    """Tests des pages Markdown et des bannières."""

    def test_banners_admin_crud_and_random(self):
        """Gestion des bannières par un administrateur et tirage aléatoire."""
        from PIL import Image

        buffer = io.BytesIO()
        Image.new('RGB', (40, 20), 'red').save(buffer, 'PNG')
        self.login('admin')
        self.assertEqual(self.client.get('/api/banners/random').status_code, 404)
        self.assertEqual(self.client.get('/api/banners').json, {'items': []})
        files_data = {'file': (io.BytesIO(buffer.getvalue()), 'Ma bannière.png')}
        bad = self.mutate(
            'post',
            '/api/banners',
            data={'file': (io.BytesIO(b'pas une image'), 'x.png')},
            content_type='multipart/form-data',
        )
        self.assertEqual(bad.status_code, 422)
        created = self.mutate('post', '/api/banners', data=files_data, content_type='multipart/form-data')
        self.assertEqual(created.status_code, 201, created.json)
        name = created.json['name']
        self.assertEqual(self.mutate('put', f'/api/banners/{name}', {'position': 80}).json['position'], 80)
        self.assertEqual(self.mutate('put', f'/api/banners/{name}', {'position': 101}).status_code, 422)
        self.assertEqual(self.mutate('put', '/api/banners/../x.png', {'position': 5}).status_code, 404)
        self.assertEqual(self.client.get('/api/banners/random').json, {'name': name, 'position': 80})
        self.assertEqual(self.fetch(f'/api/banners/{name}/image').mimetype, 'image/png')
        self.assertEqual(self.client.get('/api/banners/%2e%2e%2fx/image').status_code, 404)
        self.login('bob')
        self.assertEqual(self.client.get('/api/banners').status_code, 403)
        self.assertEqual(self.mutate('delete', f'/api/banners/{name}').status_code, 403)
        self.login('admin')
        self.assertEqual(self.mutate('delete', f'/api/banners/{name}').status_code, 204)
        self.assertEqual(self.client.get('/api/banners').json, {'items': []})

    def test_pages_revisions_and_sanitization(self):
        """Révisions des pages et nettoyage du HTML produit."""
        directory = Path(self.settings['paths']['pages']) / 'notice'
        directory.mkdir(parents=True)
        (directory / 'current.md').write_text('Ancienne notice')
        self.assertEqual(self.client.get('/api/pages/notice').json['contenu'], 'Ancienne notice')
        self.assertEqual(self.mutate('put', '/api/pages/notice', {'contenu': 'Test'}).status_code, 403)
        self.login('admin')
        response = self.mutate(
            'put', '/api/pages/notice', {'contenu': '# Nouveau\n<script>alert(1)</script>[clic](javascript:alert(1))'}
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('<script', response.json['html'])
        self.assertNotIn('javascript:', response.json['html'])
        self.assertEqual((directory / 'current.md').read_text(), response.json['contenu'])
        revision = next(directory.glob('rev_*.md'))
        self.assertEqual(revision.read_text(), 'Ancienne notice')
        self.assertEqual(len(list((Path(self.settings['paths']['pages']) / 'notice').glob('rev_*.md'))), 1)
        self.assertEqual(self.client.get('/api/pages/bad.name').status_code, 404)

    def test_banners_and_taxhub_settings(self):
        """Validation des réglages des bannières et de TaxHub."""

        def load(**change):
            """Charge la configuration après modification de sections.

            Paramètres :
                **change : sections à fusionner dans la configuration (ex. `paths={...}`).

            Retourne :
                la configuration validée.
            """
            settings = copy.deepcopy(self.settings)
            for section, values in change.items():
                settings.setdefault(section, {}).update(values)
            self.config_path.write_text(yaml.safe_dump(settings))
            return load_settings(self.config_path)

        self.assertEqual(load()['paths']['banners'], Path(self.settings['paths']['banners']).resolve())
        del self.settings['paths']['banners']
        self.assertEqual(load()['paths']['banners'], (ROOT / 'backend/bannières').resolve())
        self.assertEqual(
            load(paths={'banners': 'backend/autres'})['paths']['banners'], (ROOT / 'backend/autres').resolve()
        )
        for bad in ('ancien_animalle/static/bannieres', '', 5):
            with self.assertRaises(ValueError):
                load(paths={'banners': bad})
        self.assertEqual(load(taxhub={'api_url': 'https://t.test/api/'})['taxhub']['api_url'], 'https://t.test/api')
        for empty in ('', None):
            self.assertEqual(load(taxhub={'api_url': empty})['taxhub']['api_url'], '')
        self.settings.pop('taxhub', None)
        self.assertEqual(load()['taxhub']['api_url'], '')
        for bad in ('ftp://t.test', 'pas une adresse', 3):
            with self.assertRaisesRegex(ValueError, 'taxhub.api_url'):
                load(taxhub={'api_url': bad})
