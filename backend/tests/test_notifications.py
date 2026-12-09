"""Notifications par courriel et proxy sortant."""

import re
from unittest.mock import patch

import yaml
from base import ROOT, ApiTestCase

from animmalle import richmail
from animmalle.config import load_settings
from animmalle.models import Utilisateur


class NotificationsTests(ApiTestCase):
    """Tests des notifications par courriel."""

    def test_comment_notifies_animation_creator(self):
        """Un commentaire prévient le créateur de l'animation."""
        with self.db() as db:
            db.get(Utilisateur, self.account_id('alice')).email = 'alice@test.org'
            db.commit()
        key = self.mutate('post', '/api/animations', {**self.animation_data(), 'titre': 'Les <loups>'}).json['id']
        with patch('animmalle.notifications.send_later') as send:
            path = f'/api/animations/{key}/comments'
            self.assertEqual(self.mutate('post', path, {'commentaire': 'Note personnelle'}).status_code, 201)
            send.assert_not_called()  # commentaire du créateur
            self.login('admin')
            self.assertEqual(self.mutate('post', path, {'commentaire': 'Très <bien>\nMerci'}).status_code, 201)
            send.assert_called_once()
            recipients, subject, body, html = send.call_args.args
            self.assertEqual(recipients, ['alice@test.org'])
            self.assertIn('Les <loups>', subject)
            self.assertIn('Animation : Les <loups>', body)
            self.assertIn('Auteur du commentaire : admin', body)
            self.assertIn('Très <bien>\nMerci', body)
            self.assertIn(f'/animations/{key}', body)
            self.assertIn('Les &lt;loups&gt;', html)
            self.assertIn('<strong>admin</strong>', html)
            self.assertIn('Très &lt;bien&gt;<br>Merci', html)
            self.assertIn(f'/animations/{key}"', html)

    def test_pending_animation_notifies_administrators(self):
        """Une animation « À valider » prévient les administrateurs."""
        self.login('bob')
        # Un administrateur désigné ici et un administrateur de l'annuaire (connecté à la création du premier).
        self.external_account(email='chef@exemple.org', role='administrateur', nom='Chef')
        with self.db() as db:
            for name in ('admin', 'bob'):  # bob, animateur, ne doit rien recevoir
                db.get(Utilisateur, self.account_id(name)).email = f'{name}@test.org'
            db.commit()
        self.login('alice')
        data = {
            **self.animation_data(),
            'titre': 'Les <loups>',
            'description': '<p>Première</p><p>Seconde &amp; fin</p>',
        }
        with patch('animmalle.notifications.send_later') as send:
            key = self.mutate('post', '/api/animations', data).json['id']
            send.assert_not_called()  # Brouillon
            pending = {**data, 'statut': 2}
            self.assertEqual(self.mutate('put', f'/api/animations/{key}', pending).status_code, 200)
            send.assert_called_once()
            recipients, subject, body, html = send.call_args.args
            self.assertEqual(recipients, ['admin@test.org', 'chef@exemple.org'])
            self.assertIn('en attente de validation', subject)
            self.assertIn('EN ATTENTE DE VALIDATION', body)
            self.assertIn('Première\nSeconde & fin', body)
            self.assertIn('Les &lt;loups&gt;', html)
            self.assertIn('Créateur : alice', body)
            self.assertIn('Créateur : <strong>alice</strong>', html)
            self.assertIn('Seconde &amp; fin', html)
            rich = (
                '<p style="text-align: center"><strong>Gras</strong> <em>italique</em> <i class="pi pi-star"></i></p>'
                '<blockquote><p>Cité</p></blockquote><table><tbody><tr><th><p>Titre</p></th></tr>'
                '<tr><td colspan="2"><p>Case</p></td></tr></tbody></table><ul><li><p>Puce</p></li></ul>'
            )
            formatted = richmail.render(rich + '<script>alert(1)</script>')
            for expected in (
                '<strong>Gras</strong>',
                '<em>italique</em>',
                'margin: 0 0 0.5em; text-align:center',
                '<blockquote style="',
                '“',
                '”',
                '<table style="border-collapse: collapse',
                '<th style="border: 1px solid',
                '<td colspan="2" style="border',
                '<p style="margin: 0">Case',
                '<ul style="',
                'Puce',
            ):
                self.assertIn(expected, formatted)
            self.assertNotIn('<script', formatted)
            self.assertNotIn('pi-star', formatted)
            self.assertIn('<i style="font-style: normal">⭐</i>', formatted)
            # Chaque icône proposée par l'éditeur a son émoji.
            editor = (ROOT / 'frontend/app/components/RichEditor.vue').read_text()
            icons = re.findall(r"'([a-z0-9-]+)'", editor.split('const icons = [')[1].split(']')[0])
            self.assertEqual(set(icons), set(richmail.EMOJIS))
            self.assertIn('a &lt; b<br>suite</p>', richmail.render('a < b\nsuite'))
            send.reset_mock()
            self.mutate('post', '/api/animations', {**pending, 'description': rich})
            self.assertIn('<table style="', send.call_args.args[3])
            self.assertIn(f'href="http://front.test/animations/{key}"', html)
            self.assertIn('>Consulter la fiche</a>', html)
            self.mutate('put', f'/api/animations/{key}', pending)
            send.assert_called_once()  # déjà « À valider »
            send.reset_mock()
            self.assertEqual(self.mutate('post', '/api/animations', pending).status_code, 201)
            send.assert_called_once()  # créée directement « À valider »
            send.reset_mock()
            self.login('admin')
            self.mutate('post', '/api/animations', {**data, 'statut': 1})
            send.assert_not_called()

    def test_pending_animation_mail_content_and_failure(self):
        """Contenu du message d'animation en attente et comportement en cas d'échec d'envoi."""
        with self.db() as db:
            account = db.get(Utilisateur, self.account_id('alice'))
            account.email, account.role = 'alice@test.org', 'administrateur'
            db.commit()
        self.app.extensions['settings']['mail'] = {
            'enabled': True,
            'host': 'smtp.test',
            'port': 587,
            'starttls': True,
            'sender': 'app@test.org',
        }
        with patch('animmalle.notifications.Thread') as thread, patch('animmalle.notifications.smtplib.SMTP') as smtp:
            response = self.mutate('post', '/api/animations', {**self.animation_data(), 'statut': 2})
            self.assertEqual(response.status_code, 201)
            smtp.assert_not_called()  # hors requête
            thread.call_args.kwargs['target']()
            message = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
            self.assertEqual(message['To'], 'alice@test.org')
            self.assertIn('Consulter la fiche', message.get_body(('html',)).get_content())
            self.assertIn('Consulter la fiche', message.get_body(('plain',)).get_content())
            smtp.side_effect = OSError
            thread.call_args.kwargs['target']()  # panne SMTP journalisée, sans erreur

    def test_notification_and_proxy(self):
        """Notification de modification d'une page et prise en compte du proxy."""
        self.login('admin')
        self.app.extensions['settings']['mail'] = {
            'enabled': True,
            'host': 'smtp.test',
            'port': 587,
            'starttls': True,
            'sender': 'app@test.org',
            'recipients': ['admin@test.org'],
        }
        with patch('animmalle.notifications.smtplib.SMTP') as smtp:
            response = self.mutate('put', '/api/pages/notice', {'contenu': 'Notice'})
            self.assertEqual(response.json['notification'], 'sent')
            smtp.return_value.__enter__.return_value.send_message.assert_called_once()
        with patch('animmalle.notifications.smtplib.SMTP', side_effect=OSError):
            response = self.mutate('put', '/api/pages/notice', {'contenu': 'Autre notice'})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json['notification'], 'failed')
        self.app.extensions['settings']['mail'].update(use_ssl=True, starttls=False, port=465)
        with (
            patch('animmalle.notifications.smtplib.SMTP') as plain,
            patch('animmalle.notifications.smtplib.SMTP_SSL') as secure,
        ):
            response = self.mutate('put', '/api/pages/notice', {'contenu': 'Notice chiffrée'})
            self.assertEqual(response.json['notification'], 'sent')
            plain.assert_not_called()
            self.assertEqual(secure.call_args.args, ('smtp.test', 465))
            secure.return_value.__enter__.return_value.starttls.assert_not_called()
            secure.return_value.__enter__.return_value.send_message.assert_called_once()
        self.settings['mail'] = {**self.app.extensions['settings']['mail'], 'recipients': []}
        for invalid in ({'starttls': True}, {'use_ssl': 'oui'}):
            self.config_path.write_text(yaml.safe_dump({**self.settings, 'mail': {**self.settings['mail'], **invalid}}))
            with self.assertRaisesRegex(ValueError, 'use_ssl'):
                load_settings(self.config_path)
        self.config_path.write_text(yaml.safe_dump(self.settings))
        self.assertTrue(load_settings(self.config_path)['mail']['use_ssl'])
        self.assertEqual(self.app.wsgi_app.x_for, 0)
        self.assertEqual(self.app.wsgi_app.x_host, 0)
