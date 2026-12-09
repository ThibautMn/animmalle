"""Sécurité, chantier 2 : conversions lourdes plafonnées, mises en cache et refusées en cas de saturation."""

import fcntl
import io
import json
import os
import subprocess
import time
from pathlib import Path
from unittest.mock import MagicMock, patch
from zipfile import ZipFile

import yaml
from base import ApiTestCase, sample

from animmalle import files
from animmalle.config import load_settings
from animmalle.files import limits


def upload(test, name, content):
    """Téléverse un média multipart et vérifie le code 201.

    Paramètres :
        test : cas de test fournissant `mutate` et `material_data`.
        name : nom du fichier.
        content : contenu du fichier (octets).

    Retourne :
        l'identifiant du média créé.
    """
    result = test.mutate(
        'post',
        '/api/media',
        content_type='multipart/form-data',
        data={'data': json.dumps(test.material_data()), 'file': (io.BytesIO(content), name)},
    )
    return result.json['id']


def fake_office(command, **kwargs):
    """Simule LibreOffice : écrit un PDF factice dans le dossier de sortie demandé.

    Paramètres :
        command : commande LibreOffice.
        **kwargs : options de `subprocess.run` (ignorées).

    Retourne :
        rien.
    """
    output = Path(command[command.index('--outdir') + 1])
    (output / (Path(command[-1]).stem + '.pdf')).write_bytes(b'%PDF converted')


class ConfigTests(ApiTestCase):
    """Tests de la validation des limites de traitement dans la configuration."""

    def load(self, **backend):
        """Charge la configuration après avoir modifié la section `backend`.

        Paramètres :
            **backend : valeurs de `backend` à remplacer.

        Retourne :
            la configuration validée.
        """
        self.settings['backend'].update(backend)
        self.config_path.write_text(yaml.safe_dump(self.settings))
        return load_settings(self.config_path)

    def test_defaults_keep_conversion_below_gunicorn_timeout(self):
        """Les valeurs par défaut gardent le délai de conversion sous celui de Gunicorn."""
        for key in ('conversion_timeout', 'max_conversions', 'max_transcodes', 'max_export_mb', 'cache_max_mb'):
            self.settings['backend'].pop(key, None)
        self.settings['gunicorn']['timeout'] = 30
        backend = self.load()['backend']
        self.assertEqual(backend['conversion_timeout'], 25)
        self.assertEqual((backend['max_conversions'], backend['max_export_mb']), (2, 512))

    def test_invalid_limits_are_refused(self):
        """Les limites invalides sont refusées."""
        timeout = self.settings['gunicorn']['timeout']
        for key, value in (
            ('conversion_timeout', timeout),
            ('conversion_timeout', 0),
            ('max_conversions', 0),
            ('max_transcodes', True),
            ('max_export_mb', 'beaucoup'),
            ('cache_max_mb', 0),
        ):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.load(**{key: value})


class ToolLimitsTests(ApiTestCase):
    """Tests des limites appliquées aux outils externes (délai, budget, créneaux, transcodages)."""

    def test_timeout_is_capped_by_conversion_timeout(self):
        """Le délai d'un outil est plafonné par `conversion_timeout`."""
        self.assertLess(self.settings['backend']['conversion_timeout'], self.settings['gunicorn']['timeout'])
        with self.app.test_request_context(), patch('subprocess.run') as run:
            files.run_tool(['outil'], 120)
        self.assertEqual(run.call_args.kwargs['timeout'], self.settings['backend']['conversion_timeout'])

    def test_request_budget_is_enforced(self):
        """Le budget de temps de la requête est appliqué."""
        with self.app.test_request_context(), patch('subprocess.run') as run:
            self.app.preprocess_request()
            with files.deadline(0):
                with self.assertRaises(subprocess.TimeoutExpired):
                    files.run_tool(['outil'], 30)
            run.assert_not_called()
            files.run_tool(['outil'], 30)
            self.assertLessEqual(run.call_args.kwargs['timeout'], self.settings['gunicorn']['timeout'] * 0.8)

    def test_office_conversion_uses_capped_timeout_and_is_cached(self):
        """La conversion bureautique utilise le délai plafonné et son résultat est mis en cache."""
        key = upload(self, 'doc.odt', sample('odt'))
        with patch('shutil.which', return_value='/usr/bin/libreoffice'):
            with patch('subprocess.run', side_effect=fake_office) as run:
                first = self.fetch(f'/api/media/{key}/preview')
                second = self.fetch(f'/api/media/{key}/preview')
        self.assertEqual((first.data, second.data), (b'%PDF converted', b'%PDF converted'))
        self.assertEqual(run.call_count, 1)  # le deuxième aperçu vient du cache disque
        self.assertLess(run.call_args.kwargs['timeout'], self.settings['gunicorn']['timeout'])

    def test_saturated_slots_answer_503_without_running_the_tool(self):
        """Des créneaux saturés donnent un 503 sans lancer l'outil."""
        key = upload(self, 'doc.odt', sample('odt'))
        with self.app.app_context():
            lock_dir = files.storage.thumbnail_directory() / 'verrous'
        lock_dir.mkdir(parents=True)
        held = []
        for number in range(self.settings['backend']['max_conversions']):
            descriptor = os.open(lock_dir / f'conversion-{number}.lock', os.O_CREAT | os.O_RDWR)
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            held.append(descriptor)
        self.addCleanup(lambda: [os.close(descriptor) for descriptor in held])
        with (
            patch.object(limits, 'SLOT_WAIT_SECONDS', 0),
            patch('shutil.which', return_value='/usr/bin/libreoffice'),
            patch('subprocess.run') as run,
        ):
            response = self.client.get(f'/api/media/{key}/preview')
            self.assertEqual(response.status_code, 503)
            self.assertIn('réessayez', response.json['error']['message'])
            run.assert_not_called()
        # Un créneau libéré redonne accès.
        os.close(held.pop())
        with (
            patch('shutil.which', return_value='/usr/bin/libreoffice'),
            patch('subprocess.run', side_effect=fake_office),
        ):
            self.assertEqual(self.fetch(f'/api/media/{key}/preview').status_code, 200)

    def test_transcodes_in_progress_are_limited(self):
        """Le nombre de transcodages simultanés est limité."""
        key = upload(self, 'film.avi', sample('avi'))
        with self.app.app_context():
            directory = files.storage.thumbnail_directory() / 'lecture'
        directory.mkdir(parents=True)
        for name in ('a', 'b'):
            (directory / f'{name}.part').write_bytes(b'')
        with patch('shutil.which', return_value='/usr/bin/ffmpeg'), patch('subprocess.Popen') as popen:
            self.assertEqual(self.client.get(f'/api/media/{key}/preview').status_code, 503)
            popen.assert_not_called()
        old = time.time() - limits.TRANSCODE_STALE_SECONDS - 10
        for part in directory.glob('*.part'):
            os.utime(part, (old, old))  # périmés : ne comptent plus
        with patch('shutil.which', return_value='/usr/bin/ffmpeg'), patch('subprocess.Popen') as popen:
            popen.return_value = MagicMock(wait=MagicMock(return_value=0))
            self.client.get(f'/api/media/{key}/preview').close()
            popen.assert_called_once()


class CachePurgeTests(ApiTestCase):
    """Tests de la purge du cache des vignettes et conversions."""

    def test_oldest_files_are_purged_first_and_kept_file_survives(self):
        """Les fichiers les plus anciens sont purgés d'abord ; le fichier conservé survit."""
        self.settings['backend']['cache_max_mb'] = 1
        self.app.extensions['settings']['backend']['cache_max_mb'] = 1
        with self.app.app_context():
            directory = files.storage.thumbnail_directory()
            directory.mkdir(parents=True)
            now = time.time()
            for age, name in enumerate(('vieux.jpg', 'milieu.pdf', 'recent.jpg', 'nouveau.jpg')):
                path = directory / name
                path.write_bytes(b'x' * 600_000)
                os.utime(path, (now - 100 + age, now - 100 + age))
            (directory / 'autre.part').write_bytes(b'x' * 2_000_000)
            limits.purge_cache(directory, keep=directory / 'vieux.jpg')
            left = sorted(path.name for path in directory.iterdir())
        # 1 Mio ne tient qu'un fichier de 600 ko : `vieux` est protégé, les plus anciens des autres partent.
        self.assertEqual(left, ['autre.part', 'vieux.jpg'])


class ExportTests(ApiTestCase):
    """Tests de l'export en kit ZIP : médias, doublons, limite de taille et délais."""

    def animation_with_media(self, *contents):
        """Crée une animation dont la séquence utilise un média PDF par contenu fourni.

        Paramètres :
            *contents : contenus (octets) des PDF à téléverser.

        Retourne :
            l'animation créée (JSON).
        """
        ids = [upload(self, f'doc{i}.pdf', content) for i, content in enumerate(contents)]
        data = self.animation_data()
        data['sequences'][0]['materiel'] = ids
        return self.mutate('post', '/api/animations', data).json

    def test_export_is_streamed_from_a_temporary_file_with_all_media(self):
        """Le kit est envoyé depuis un fichier temporaire avec tous les médias."""
        item = self.animation_with_media(sample('pdf', b'un'), sample('pdf', b'deux'))
        with patch('shutil.which', return_value=None):
            response = self.fetch(f'/api/animations/{item["id"]}/download')
        self.assertEqual(response.status_code, 200)
        with ZipFile(io.BytesIO(response.data)) as archive:
            self.assertEqual(len([name for name in archive.namelist() if name.startswith('medias/')]), 2)

    def test_identical_media_are_added_once(self):
        """Des médias identiques ne sont ajoutés qu'une fois."""
        item = self.animation_with_media(sample('pdf', b'meme'), sample('pdf', b'meme'))
        with patch('shutil.which', return_value=None):
            response = self.fetch(f'/api/animations/{item["id"]}/download')
        with ZipFile(io.BytesIO(response.data)) as archive:
            self.assertEqual(len([name for name in archive.namelist() if name.startswith('medias/')]), 1)

    def test_export_over_the_limit_is_refused_with_a_clear_message(self):
        """Un export au-delà de la limite est refusé avec un message clair."""
        item = self.animation_with_media(*(sample('pdf') + bytes([97 + i]) * 450_000 for i in range(3)))
        self.app.extensions['settings']['backend']['max_export_mb'] = 1
        response = self.client.get(f'/api/animations/{item["id"]}/download')
        self.assertEqual(response.status_code, 422)
        self.assertIn('Kit trop volumineux (limite : 1 Mo)', response.json['error']['message'])
        self.app.extensions['settings']['backend']['max_export_mb'] = 512
        with patch('shutil.which', return_value=None):
            self.assertEqual(self.fetch(f'/api/animations/{item["id"]}/download').status_code, 200)

    def test_pdf_conversion_runs_under_gunicorn_timeout(self):
        """La conversion PDF s'exécute sous le délai de Gunicorn."""
        item = self.animation_with_media(sample('pdf', b'un'))
        timeouts = []

        def run(command, **kwargs):
            """Simule `subprocess.run` en enregistrant le délai reçu.

            Paramètres :
                command : commande qui aurait été exécutée.
                **kwargs : options de `subprocess.run` (dont `timeout`).

            Retourne :
                un résultat simulé.
            """
            timeouts.append(kwargs['timeout'])
            if command[0].endswith(('libreoffice', 'soffice')):
                fake_office(command)

        with patch('shutil.which', side_effect=lambda name: f'/usr/bin/{name}' if name != 'pdftoppm' else None):
            with patch('subprocess.run', side_effect=run):
                response = self.fetch(f'/api/animations/{item["id"]}/download')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(timeouts)
        self.assertLess(max(timeouts), self.settings['gunicorn']['timeout'])
        with ZipFile(io.BytesIO(response.data)) as archive:
            self.assertTrue(any(name.endswith('.pdf') for name in archive.namelist()))
