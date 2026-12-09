"""Sécurité, chantier 3 : fichiers non fiables, démultiplexeurs imposés, bac à sable et limites de ressources."""

import io
import json
import shutil
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import yaml
from base import ApiTestCase, sample
from PIL import Image
from werkzeug.exceptions import HTTPException

from animmalle import files
from animmalle.config import load_settings
from animmalle.files import previews, sandbox, storage


def send(test, name, content, path='/api/media'):
    """Envoie un média multipart avec un fichier.

    Paramètres :
        test : cas de test fournissant `mutate` et `material_data`.
        name : nom du fichier envoyé.
        content : contenu du fichier (octets).
        path : route d'envoi.

    Retourne :
        la réponse de l'API.
    """
    return test.mutate(
        'post',
        path,
        content_type='multipart/form-data',
        data={'data': json.dumps(test.material_data()), 'file': (io.BytesIO(content), name)},
    )


def png():
    """Petite image PNG valide.

    Retourne :
        le contenu du PNG (octets).
    """
    buffer = io.BytesIO()
    Image.new('RGB', (4, 4)).save(buffer, 'PNG')
    return buffer.getvalue()


class ContentCheckTests(ApiTestCase):
    """Tests du contrôle de contenu des fichiers téléversés."""

    def setUp(self):
        """Connecte un administrateur.

        Retourne :
            rien.
        """
        super().setUp()
        self.login('admin')

    def test_playlist_disguised_as_video_is_refused(self):
        """Une playlist déguisée en vidéo ou en son est refusée."""
        playlist = b'#EXTM3U\n#EXT-X-VERSION:3\nfile:///etc/passwd\n'
        for name in ('film.mp4', 'film.avi', 'film.m4v', 'son.wma', 'son.mp3'):
            with self.subTest(name=name):
                response = send(self, name, playlist)
                self.assertEqual(response.status_code, 422)
                self.assertIn('ne correspond pas', response.json['error']['message'])

    def test_files_not_matching_their_extension_are_refused(self):
        """Un fichier dont le contenu ne correspond pas à l'extension est refusé."""
        for name, content in (
            ('faux.pdf', b"ceci n'est pas un pdf"),
            ('faux.png', b'%PDF-1.4'),
            ('faux.jpg', png()),  # image valide mais d'un autre format
            ('faux.docx', sample('odt')),
            ('faux.odt', b'texte'),
            ('faux.pptx', sample('pdf')),
            ('faux.ppt', b'texte'),
            ('faux.zip', b'texte'),
        ):
            with self.subTest(name=name):
                self.assertEqual(send(self, name, content).status_code, 422)

    def test_valid_files_are_accepted(self):
        """Des fichiers valides de chaque format sont acceptés."""
        for name, content in (
            ('ok.pdf', sample('pdf')),
            ('ok.png', png()),
            ('ok.odt', sample('odt')),
            ('ok.docx', sample('docx')),
            ('ok.pptx', sample('pptx')),
            ('ok.mp4', sample('mp4')),
            ('ok.avi', sample('avi')),
            ('ok.wma', sample('wma')),
            ('ok.mp3', sample('mp3')),
            ('ok.zip', sample('zip')),
            ('ok.ppt', bytes.fromhex('d0cf11e0a1b11ae1') + b'0'),
        ):
            with self.subTest(name=name):
                self.assertEqual(send(self, name, content).status_code, 201)

    def test_refused_upload_leaves_no_file_behind(self):
        """Un envoi refusé ne laisse aucun fichier sur le disque."""
        send(self, 'faux.pdf', b'rien')
        self.assertEqual(list(Path(self.tmp.name).rglob('*faux.pdf')), [])
        self.assertEqual(
            [path for path in Path(self.tmp.name).rglob('*') if path.is_file() and 'upload' in str(path)], []
        )

    def test_content_check_helper_ignores_unknown_extensions(self):
        """Le contrôle ignore les extensions sans règle connue."""
        with tempfile.NamedTemporaryFile() as handle:
            handle.write(b'n importe quoi')
            handle.flush()
            self.assertTrue(storage.content_matches(handle.name, 'xyz'))


class FfmpegOptionsTests(unittest.TestCase):
    """Tests des restrictions appliquées aux appels de ffmpeg et ffprobe."""

    def test_input_options_restrict_protocol_and_demuxer(self):
        """Les options d'entrée limitent le protocole et le démultiplexeur."""
        options = previews.ffmpeg_input(Path('/x/film.avi'))
        self.assertEqual(options, ['-protocol_whitelist', 'file', '-format_whitelist', 'avi', '-i', '/x/film.avi'])
        self.assertNotIn('hls', ','.join(previews.DEMUXERS.values()) + previews.DEFAULT_DEMUXERS)
        self.assertNotIn('concat', previews.DEFAULT_DEMUXERS)
        self.assertIn('mov', previews.ffmpeg_input(Path('/x/inconnu.xyz'))[3])

    def test_probe_and_frames_use_the_restrictions(self):
        """La sonde et l'extraction d'images appliquent les restrictions."""
        source = Path('/x/film.mp4')
        calls = []
        with patch(
            'subprocess.run', side_effect=lambda command, **kw: calls.append(command) or MagicMock(stdout='h264,100')
        ):
            with patch('shutil.which', return_value='/usr/bin/ffprobe'):
                previews.needs_video_conversion(source)
        self.assertEqual(len(calls), 1)
        self.assertIn('-protocol_whitelist', calls[0])
        self.assertEqual(calls[0][calls[0].index('-format_whitelist') + 1], 'mov,mp4,m4a,3gp,3g2,mj2')

    def test_transcoding_script_restricts_protocol_and_format(self):
        """Les scripts de transcodage limitent le protocole et le format."""
        for script in (previews.TRANSCODE_SCRIPT, previews.AUDIO_TRANSCODE_SCRIPT):
            self.assertIn('-protocol_whitelist file -format_whitelist "$1" -i "$2"', script)


class SandboxTests(ApiTestCase):
    """Tests de l'isolation des outils externes (commande construite, sans exécution réelle)."""

    def test_command_is_wrapped_without_network_nor_config(self):
        """La commande est enveloppée par `bwrap`, sans réseau ni accès à la configuration."""
        self.settings['backend']['sandbox'] = 'auto'
        self.app.extensions['settings']['backend']['sandbox'] = 'auto'
        with self.app.app_context(), patch('shutil.which', return_value='/usr/bin/bwrap'):
            command = sandbox.wrap(['ffmpeg', '-i', '/up/a.mp4'], read=['/up/a.mp4'], write=['/work'])
        self.assertEqual(command[0], '/usr/bin/bwrap')
        self.assertIn('--unshare-all', command)  # inclut le réseau
        self.assertIn('--clearenv', command)
        self.assertEqual(command[command.index('--') + 1 :], ['ffmpeg', '-i', '/up/a.mp4'])
        self.assertIn(['--ro-bind', '/up/a.mp4', '/up/a.mp4'], [command[i : i + 3] for i in range(len(command))])
        self.assertIn(['--bind', '/work', '/work'], [command[i : i + 3] for i in range(len(command))])
        # Seul /usr (et les liens système) est visible : ni la racine, ni le YAML.
        self.assertNotIn('/', command[command.index('--ro-bind') :: 1][:2])
        self.assertFalse(any(str(self.config_path) in part for part in command))

    def test_sandbox_none_runs_the_command_unchanged(self):
        """Sans isolation, la commande est inchangée."""
        with self.app.app_context():
            self.assertEqual(sandbox.wrap(['a', 'b']), ['a', 'b'])

    def test_required_sandbox_without_bwrap_fails(self):
        """Une isolation exigée sans `bwrap` échoue."""
        self.app.extensions['settings']['backend']['sandbox'] = 'bwrap'
        with self.app.app_context(), patch('shutil.which', return_value=None):
            with self.assertRaises(OSError):
                sandbox.wrap(['a'])

    def test_missing_bwrap_in_auto_mode_degrades(self):
        """En mode automatique, l'absence de `bwrap` dégrade sans erreur."""
        self.app.extensions['settings']['backend']['sandbox'] = 'auto'
        with self.app.app_context(), patch('shutil.which', return_value=None):
            self.assertEqual(sandbox.wrap(['a']), ['a'])

    def test_run_tool_applies_resource_limits(self):
        """`run_tool` applique les limites de ressources."""
        with self.app.app_context(), patch('subprocess.run') as run:
            files.run_tool(['outil'], 10)
        preexec = run.call_args.kwargs['preexec_fn']
        with patch('resource.setrlimit') as setrlimit:
            preexec()
        names = {call.args[0] for call in setrlimit.call_args_list}
        import resource

        self.assertEqual(names, {resource.RLIMIT_CPU, resource.RLIMIT_AS, resource.RLIMIT_FSIZE, resource.RLIMIT_CORE})

    def test_office_conversion_passes_source_and_work_directory(self):
        """La conversion LibreOffice reçoit la source et le dossier de travail."""
        with self.app.app_context(), patch('shutil.which', return_value='/usr/bin/soffice'):
            with tempfile.TemporaryDirectory() as root, patch('animmalle.files.office.run_tool') as run:
                root = Path(root)
                with self.assertRaises(HTTPException):
                    files.office_to_pdf(Path('/up/a.odt'), root, 30)
        self.assertEqual(run.call_args.kwargs['read'], [Path('/up/a.odt')])
        self.assertEqual(run.call_args.kwargs['write'], [root])

    def test_invalid_sandbox_settings_are_refused(self):
        """Les réglages d'isolation invalides sont refusés."""
        for key, value in (('sandbox', 'docker'), ('sandbox_memory_mb', 10), ('sandbox_memory_mb', 'x')):
            with self.subTest(key=key):
                self.settings['backend'][key] = value
                self.config_path.write_text(yaml.safe_dump(self.settings))
                with self.assertRaises(ValueError):
                    load_settings(self.config_path)
                self.settings['backend'].pop(key)


@unittest.skipUnless(shutil.which('bwrap'), 'bubblewrap absent')
class RealSandboxTests(ApiTestCase):
    """Tests de l'isolation avec un vrai `bwrap` (ignorés s'il est absent)."""

    def run_sandboxed(self, args, **kw):
        """Exécute une commande réellement isolée par `bwrap`.

        Paramètres :
            args : commande à lancer.
            **kw : liaisons `read` et `write` transmises à `sandbox.wrap`.

        Retourne :
            le résultat de `subprocess.run` (sortie capturée).
        """
        self.app.extensions['settings']['backend']['sandbox'] = 'bwrap'
        with self.app.app_context():
            return subprocess.run(sandbox.wrap(args, **kw), capture_output=True, text=True, timeout=30)

    def test_config_file_is_not_visible(self):
        """Le fichier de configuration n'est pas visible dans le bac à sable."""
        result = self.run_sandboxed(['cat', str(self.config_path)])
        self.assertNotEqual(result.returncode, 0)

    def test_source_is_read_only_and_workdir_writable(self):
        """La source est en lecture seule et le dossier de travail en écriture."""
        source = Path(self.tmp.name) / 'source.txt'
        source.write_text('contenu')
        work = Path(self.tmp.name) / 'work'
        work.mkdir()
        result = self.run_sandboxed(
            ['sh', '-c', f'cat {source} && echo ok > {work}/sortie && ! echo x > {source}'], read=[source], write=[work]
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((work / 'sortie').read_text(), 'ok\n')
        self.assertEqual(source.read_text(), 'contenu')

    def test_network_is_unavailable(self):
        # Un service écoute sur le loopback de l'hôte : le bac à sable (réseau isolé) ne doit pas l'atteindre.
        """Le réseau est inaccessible depuis le bac à sable."""
        with socket.socket() as server:
            server.bind(('127.0.0.1', 0))
            server.listen()
            port = server.getsockname()[1]
            code = f'import socket; socket.create_connection(("127.0.0.1", {port}), 2)'
            self.assertNotEqual(self.run_sandboxed(['python3', '-c', code]).returncode, 0)
            self.assertEqual(subprocess.run(['python3', '-c', code], timeout=10).returncode, 0)  # témoin hors bac


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('bwrap'), 'ffmpeg ou bubblewrap absent')
class RealFfmpegTests(ApiTestCase):
    """Tests avec un vrai ffmpeg (ignorés s'il est absent)."""

    def test_playlist_is_not_read_even_with_a_video_extension(self):
        """Une playlist n'est pas lue, même avec une extension vidéo."""
        secret = Path(self.tmp.name) / 'secret.txt'
        secret.write_text('SECRET')
        fake = Path(self.tmp.name) / 'film.mp4'
        fake.write_text(f'#EXTM3U\n#EXTINF:1,\nfile:{secret}\n')
        result = subprocess.run(
            ['ffprobe', '-v', 'error', *previews.ffmpeg_input(fake)], capture_output=True, text=True, timeout=30
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('SECRET', result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
