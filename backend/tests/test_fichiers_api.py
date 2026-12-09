"""Envoi, vignettes, aperçus et en-têtes des routes de fichiers."""

import io
import json
import shutil
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

from base import ApiTestCase, sample


class FichiersApiTests(ApiTestCase):
    """Tests de l'API des fichiers : envoi, vignettes, aperçus et conversions."""

    def test_upload_too_large_has_french_message(self):
        """Un envoi trop volumineux est refusé avec un message en français."""
        self.login('admin')
        self.app.config['MAX_CONTENT_LENGTH'] = 1024 * 1024
        response = self.mutate(
            'post',
            '/api/media',
            data={'data': '{}', 'file': (io.BytesIO(b'x' * 2 * 1024 * 1024), 'a.mp4')},
            content_type='multipart/form-data',
        )
        self.assertEqual(response.status_code, 413)
        self.assertIn('limite : 1 Mo', response.json['error']['message'])

    def test_files_config_lists_allowed_extensions(self):
        """La configuration des fichiers liste les extensions autorisées."""
        response = self.client.get('/api/files/config')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['allowed_extensions'], sorted(self.settings['backend']['allowed_extensions']))

    def test_material_thumbnail(self):
        """Vignette JPEG d'une image téléversée."""
        from PIL import Image

        picture = io.BytesIO()
        Image.new('RGBA', (2000, 1000), (255, 0, 0, 128)).save(picture, 'PNG')
        result = self.mutate(
            'post',
            '/api/media',
            content_type='multipart/form-data',
            data={'data': json.dumps(self.material_data()), 'file': (io.BytesIO(picture.getvalue()), 'grande.png')},
        )
        key = result.json['id']
        response = self.client.get(f'/api/media/{key}/thumbnail')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, 'image/jpeg')
        self.assertIn('max-age', response.headers['Cache-Control'])
        with Image.open(io.BytesIO(response.data)) as thumbnail:
            self.assertLessEqual(thumbnail.width, 480)
            self.assertLess(len(response.data), len(picture.getvalue()) + 5000)
        response.close()
        self.assertEqual(self.client.get('/api/media/999999/thumbnail').status_code, 404)
        self.login('admin')
        self.mutate('post', f'/api/media/{key}/file', data={'file': (io.BytesIO(sample('zip')), 'archive.zip')})
        self.assertEqual(self.client.get(f'/api/media/{key}/thumbnail').status_code, 415)
        self.assertEqual(self.client.get(f'/api/media/{key}').json['extension'], 'zip')
        page = io.BytesIO()
        Image.new('RGB', (600, 800), 'white').save(page, 'PDF')
        self.mutate('post', f'/api/media/{key}/file', data={'file': (io.BytesIO(page.getvalue()), 'page.pdf')})
        if shutil.which('pdftoppm'):
            response = self.client.get(f'/api/media/{key}/thumbnail')
            self.assertEqual(response.status_code, 200)
            with Image.open(io.BytesIO(response.data)) as thumbnail:
                self.assertEqual(thumbnail.width, 480)
            response.close()
        self.mutate('post', f'/api/media/{key}/file', data={'file': (io.BytesIO(b'%PDF- casse'), 'casse.pdf')})
        with patch('shutil.which', return_value=None):
            self.assertEqual(self.client.get(f'/api/media/{key}/thumbnail').status_code, 503)
        self.mutate('post', f'/api/media/{key}/file', data={'file': (io.BytesIO(sample('mp4')), 'film.mp4')})
        with patch('shutil.which', return_value=None):
            self.assertEqual(self.client.get(f'/api/media/{key}/thumbnail').status_code, 503)
        with patch('shutil.which', return_value='/usr/bin/ffmpeg'):
            with patch('subprocess.run', side_effect=subprocess.CalledProcessError(1, 'ffmpeg')):
                self.assertEqual(self.client.get(f'/api/media/{key}/thumbnail').status_code, 422)

    def test_presentation_thumbnail(self):
        """Vignette d'une présentation, via conversion PDF puis image."""
        from PIL import Image

        result = self.mutate(
            'post',
            '/api/media',
            content_type='multipart/form-data',
            data={'data': json.dumps(self.material_data()), 'file': (io.BytesIO(sample('pptx')), 'cours.pptx')},
        )
        key = result.json['id']
        self.assertEqual(self.client.get(f'/api/media/{key}').json['extension'], 'pptx')
        calls = []

        def fake_run(command, **kwargs):
            """Simule `subprocess.run` : LibreOffice produit un PDF, les autres outils une image.

            Paramètres :
                command : commande qui aurait été exécutée.
                **kwargs : options de `subprocess.run` (ignorées).

            Retourne :
                un résultat simulé.
            """
            calls.append(command[0])
            if command[0].endswith(('libreoffice', 'soffice')):
                Image.new('RGB', (10, 10)).save(
                    Path(command[command.index('--outdir') + 1]) / (Path(command[-1]).stem + '.pdf')
                )
            else:
                Image.new('RGB', (800, 450), 'white').save(command[-1] + '.jpg')

        with patch('shutil.which', side_effect=lambda name: f'/usr/bin/{name}'):
            with patch('subprocess.run', side_effect=fake_run):
                response = self.client.get(f'/api/media/{key}/thumbnail')
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, 'image/jpeg')
                response.close()
                self.client.get(f'/api/media/{key}/thumbnail').close()
        self.assertEqual(len(calls), 2)  # LibreOffice puis pdftoppm, une seule fois (cache)

    def test_audio_preview_conversion(self):
        """Aperçu audio : conversion en M4A et mise en cache."""
        result = self.mutate(
            'post',
            '/api/media',
            content_type='multipart/form-data',
            data={'data': json.dumps(self.material_data()), 'file': (io.BytesIO(sample('wma')), 'son.wma')},
        )
        key = result.json['id']
        with patch('shutil.which', return_value='/usr/bin/ffmpeg'):
            with patch('subprocess.Popen') as popen:

                def convert(command, **kwargs):
                    """Simule le transcodage audio : vérifie l'option `-vn` et écrit un fichier M4A factice.

                    Paramètres :
                        command : commande de transcodage.
                        **kwargs : options de `Popen` (ignorées).

                    Retourne :
                        un processus simulé terminé avec succès.
                    """
                    self.assertIn('-vn', command[2])
                    Path(command[-1]).write_bytes(b'm4a converti')
                    return MagicMock(wait=MagicMock(return_value=0))

                popen.side_effect = convert
                response = self.client.get(f'/api/media/{key}/preview')
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, 'audio/mp4')
                self.assertEqual(response.data, b'm4a converti')
                response.close()

    def test_video_preview_conversion(self):
        """Aperçu vidéo : conversion en MP4 et mise en cache."""
        result = self.mutate(
            'post',
            '/api/media',
            content_type='multipart/form-data',
            data={'data': json.dumps(self.material_data()), 'file': (io.BytesIO(sample('avi')), 'film.avi')},
        )
        key = result.json['id']
        with patch('shutil.which', return_value=None):
            self.assertEqual(self.client.get(f'/api/media/{key}/preview').status_code, 503)
        with patch('shutil.which', return_value='/usr/bin/ffmpeg'):
            with patch('subprocess.Popen') as popen:

                def convert(command, **kwargs):
                    """Simule le transcodage vidéo : écrit un fichier MP4 factice.

                    Paramètres :
                        command : commande de transcodage.
                        **kwargs : options de `Popen` (ignorées).

                    Retourne :
                        un processus simulé terminé avec succès.
                    """
                    Path(command[-1]).write_bytes(b'mp4 converti')
                    return MagicMock(wait=MagicMock(return_value=0))

                popen.side_effect = convert
                response = self.client.get(f'/api/media/{key}/preview')
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, 'video/mp4')
                self.assertEqual(response.data, b'mp4 converti')
                response.close()
                self.assertEqual(popen.call_count, 1)
                self.client.get(f'/api/media/{key}/preview').close()
                self.assertEqual(popen.call_count, 1)  # servi depuis le cache
        self.login('admin')
        self.mutate('post', f'/api/media/{key}/file', data={'file': (io.BytesIO(sample('avi', b'2')), 'autre.avi')})
        with patch('shutil.which', return_value='/usr/bin/ffmpeg'):
            with patch('subprocess.Popen') as popen:
                popen.return_value = MagicMock(wait=MagicMock(side_effect=subprocess.TimeoutExpired('ffmpeg', 40)))
                self.assertEqual(self.client.get(f'/api/media/{key}/preview').status_code, 503)

    def test_material_preview(self):
        """Aperçu d'un document bureautique converti en PDF."""
        result = self.mutate(
            'post',
            '/api/media',
            content_type='multipart/form-data',
            data={'data': json.dumps(self.material_data()), 'file': (io.BytesIO(sample('pdf', b'test')), 'test.pdf')},
        )
        key = result.json['id']
        response = self.client.get(f'/api/media/{key}/preview')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, 'application/pdf')
        self.assertEqual(response.data, sample('pdf', b'test'))
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        response.close()
        self.login('admin')
        self.mutate('post', f'/api/media/{key}/file', data={'file': (io.BytesIO(sample('odt')), 'test.odt')})
        with patch('shutil.which', return_value=None):
            self.assertEqual(self.client.get(f'/api/media/{key}/preview').status_code, 503)
        with patch('shutil.which', return_value='/usr/bin/libreoffice'):
            with patch('subprocess.run') as convert:

                def produce(command, **kwargs):
                    """Simule LibreOffice : écrit un PDF factice dans le dossier de sortie demandé.

                    Paramètres :
                        command : commande LibreOffice.
                        **kwargs : options de `subprocess.run` (ignorées).

                    Retourne :
                        rien.
                    """
                    output = Path(command[command.index('--outdir') + 1])
                    (output / (Path(command[-1]).stem + '.pdf')).write_bytes(b'%PDF converted')

                convert.side_effect = produce
                response = self.client.get(f'/api/media/{key}/preview')
                self.assertEqual(response.data, b'%PDF converted')
                response.close()
            self.mutate('post', f'/api/media/{key}/file', data={'file': (io.BytesIO(sample('odt', b'2')), 'autre.odt')})
            with patch('subprocess.run'):
                self.assertEqual(self.client.get(f'/api/media/{key}/preview').status_code, 422)
        self.assertEqual(self.client.get('/api/media/999999/preview').status_code, 404)

    def test_material_relations_and_invalid_upload(self):
        """Relations d'un média avec les séquences et refus d'un envoi invalide."""
        result = self.mutate('post', '/api/media', self.material_data())
        key = result.json['id']
        data = self.animation_data()
        data['sequences'][0]['materiel'] = [key]
        anim = self.mutate('post', '/api/animations', data).json
        self.login('admin')
        response = self.mutate('post', f'/api/media/{key}/file', data={'file': (io.BytesIO(b'bad'), 'test.exe')})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.mutate('delete', f'/api/media/{key}').status_code, 204)
        self.assertEqual(self.client.get(f'/api/animations/{anim["id"]}').json['sequences'][0]['materiel'], [])

    def test_file_routes_headers_and_tracking(self):
        """Mêmes en-têtes et mêmes événements de suivi pour les fichiers des médias et des outils."""
        from PIL import Image
        from sqlalchemy import select

        from animmalle.models import EvenementUsage

        picture = io.BytesIO()
        Image.new('RGB', (40, 20), 'red').save(picture, 'PNG')
        media = self.mutate(
            'post',
            '/api/media',
            content_type='multipart/form-data',
            data={'data': json.dumps(self.material_data()), 'file': (io.BytesIO(picture.getvalue()), 'image.png')},
        )
        tool = self.mutate(
            'post',
            '/api/outils',
            content_type='multipart/form-data',
            data={
                'data': json.dumps({'nom': 'Un outil', 'fk_type_outil_id': 7, 'difficulte_id': 8}),
                'file': (io.BytesIO(sample('pdf', b'test')), 'outil.pdf'),
            },
        )
        self.assertEqual((media.status_code, tool.status_code), (201, 201), (media.json, tool.json))

        for base, key, preview_type in (
            ('media', media.json['id'], 'image/png'),
            ('outils', tool.json['id'], 'application/pdf'),
        ):
            with self.subTest(base=base):
                preview = self.client.get(f'/api/{base}/{key}/preview')
                self.assertEqual((preview.status_code, preview.mimetype), (200, preview_type))
                self.assertEqual(preview.headers['Cache-Control'], 'no-store')
                self.assertEqual(preview.headers['X-Content-Type-Options'], 'nosniff')
                preview.close()
                if base == 'media':
                    thumbnail = self.client.get(f'/api/{base}/{key}/thumbnail')
                    self.assertEqual(thumbnail.mimetype, 'image/jpeg')
                    self.assertEqual(thumbnail.headers['Cache-Control'], 'private, max-age=86400')
                    self.assertEqual(thumbnail.headers['X-Content-Type-Options'], 'nosniff')
                    thumbnail.close()
                original = self.client.get(f'/api/{base}/{key}/file')
                self.assertIn('attachment', original.headers['Content-Disposition'])
                self.assertEqual(original.headers['Cache-Control'], 'no-store')
                original.close()
                kit = self.client.get(f'/api/{base}/{key}/download')
                self.assertEqual(kit.mimetype, 'application/zip')
                self.assertIn('.zip', kit.headers['Content-Disposition'])
                kit.close()
        self.assertEqual(self.client.get('/api/media/999999/file').status_code, 404)
        self.assertEqual(self.client.get('/api/outils/999999/download').status_code, 404)
        # Seuls les outils enregistrent un téléchargement (fichier et kit).
        with self.db() as db:
            events = db.execute(
                select(EvenementUsage.ressource, EvenementUsage.ressource_id).where(
                    EvenementUsage.type == 'telechargement'
                )
            ).all()
        self.assertEqual([tuple(row) for row in events], [('outil', str(tool.json['id']))] * 2)
