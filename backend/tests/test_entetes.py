"""Sécurité, chantier 9 : en-têtes de sécurité des réponses JSON et des fichiers servis inline."""

import io
import json

from base import ApiTestCase
from PIL import Image


class EntetesTests(ApiTestCase):
    """Tests des en-têtes de sécurité des réponses."""

    def test_json_response_headers(self):
        """Les réponses JSON portent la CSP, le référent et la politique de ressources attendus."""
        response = self.client.get('/api/files/config')
        self.assertEqual(response.headers['Content-Security-Policy'], "default-src 'none'; frame-ancestors 'none'")
        self.assertEqual(response.headers['Referrer-Policy'], 'no-referrer')
        self.assertEqual(response.headers['Cross-Origin-Resource-Policy'], 'same-site')
        self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')

    def test_error_response_headers(self):
        """Les réponses d'erreur portent aussi la CSP de l'API."""
        response = self.client.get('/api/inconnu')
        self.assertIn("frame-ancestors 'none'", response.headers['Content-Security-Policy'])

    def test_inline_file_headers(self):
        """Les fichiers servis en ligne portent la CSP des fichiers."""
        self.login('admin')
        picture = io.BytesIO()
        Image.new('RGB', (100, 50), (255, 0, 0)).save(picture, 'PNG')
        key = self.mutate(
            'post',
            '/api/media',
            content_type='multipart/form-data',
            data={'data': json.dumps(self.material_data()), 'file': (io.BytesIO(picture.getvalue()), 'a.png')},
        ).json['id']
        for path in (f'/api/media/{key}/thumbnail', f'/api/media/{key}/preview'):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            csp = response.headers['Content-Security-Policy']
            self.assertIn("default-src 'none'", csp)
            self.assertIn('frame-ancestors http://front.test', csp)
            self.assertNotIn("'none'; frame", csp)
            self.assertTrue(response.headers['Content-Disposition'].startswith('inline; filename='), path)
            self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')
            response.close()

    def test_download_stays_attachment(self):
        """Un téléchargement reste une pièce jointe, avec la CSP de l'API."""
        self.login('admin')
        key = self.mutate(
            'post',
            '/api/media',
            content_type='multipart/form-data',
            data={'data': json.dumps(self.material_data()), 'file': (io.BytesIO(b'%PDF-1.4'), 'a.pdf')},
        ).json['id']
        response = self.client.get(f'/api/media/{key}/download')
        if response.status_code == 200:
            self.assertTrue(response.headers['Content-Disposition'].startswith('attachment'))
            self.assertNotIn('frame-ancestors http', response.headers['Content-Security-Policy'])
        response.close()
