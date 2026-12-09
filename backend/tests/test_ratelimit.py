"""Sécurité, chantier 4 : limitation des tentatives de connexion et des requêtes coûteuses."""

import io
import json
from datetime import timedelta
from unittest.mock import patch

import yaml
from base import ApiTestCase, sample
from sqlalchemy import select

from animmalle.config import load_settings
from animmalle.models import TentativeConnexion


class RateLimitTests(ApiTestCase):
    """Tests de la limitation de débit (connexions et requêtes coûteuses)."""

    def attempt(self, login, password='faux'):
        """Tente une connexion.

        Paramètres :
            login : identifiant saisi.
            password : mot de passe saisi (faux par défaut).

        Retourne :
            la réponse de l'API.
        """
        return self.mutate('post', '/api/auth/login', {'login': login, 'password': password})

    def failures(self, login, count, password='faux'):
        """Enchaîne des connexions échouées et vérifie qu'elles répondent 401.

        Paramètres :
            login : identifiant saisi.
            count : nombre de tentatives.
            password : mot de passe saisi (faux par défaut).

        Retourne :
            rien.
        """
        for _ in range(count):
            self.assertEqual(self.attempt(login, password).status_code, 401)

    def age_attempts(self, minutes):
        """Antidate les tentatives enregistrées pour simuler l'écoulement du temps.

        Paramètres :
            minutes : durée à retrancher à chaque tentative.

        Retourne :
            rien.
        """
        with self.db() as db:
            for row in db.scalars(select(TentativeConnexion)):
                row.date -= timedelta(minutes=minutes)
            db.commit()

    def test_login_blocked_after_failures(self):
        """Après le quota d'échecs, la connexion est bloquée (429) même avec le bon mot de passe."""
        self.failures('bob', 5)
        response = self.attempt('bob', 'test-password')  # même le bon mot de passe est refusé
        self.assertEqual(response.status_code, 429)
        self.assertGreaterEqual(int(response.headers['Retry-After']), 1)
        self.assertLessEqual(int(response.headers['Retry-After']), 15 * 60)

    def test_counters_are_per_login(self):
        """Les compteurs sont propres à chaque identifiant."""
        self.failures('bob', 5)
        self.assertEqual(self.attempt('bob').status_code, 429)
        self.assertEqual(self.attempt('alice', 'test-password').status_code, 200)

    def test_login_is_normalised(self):
        """L'identifiant est normalisé (casse et espaces) pour le comptage."""
        self.failures('bob', 3)
        self.failures(' BOB ', 2)
        self.assertEqual(self.attempt('Bob').status_code, 429)

    def test_ip_limit(self):
        """La limite par adresse IP s'applique."""
        self.settings['backend']['login_attempts_per_ip'] = 6
        self.config_path.write_text(yaml.safe_dump(self.settings))
        self.app.extensions['settings']['backend']['login_attempts_per_ip'] = 6
        for number in range(6):
            self.assertEqual(self.attempt(f'inconnu{number}').status_code, 401)
        self.assertEqual(self.attempt('autre').status_code, 429)
        self.assertEqual(self.attempt('alice', 'test-password').status_code, 429)

    def test_success_after_window_expires(self):
        """La connexion redevient possible à la fin de la fenêtre."""
        self.failures('bob', 5)
        self.assertEqual(self.attempt('bob', 'test-password').status_code, 429)
        self.age_attempts(16)
        self.assertEqual(self.attempt('bob', 'test-password').status_code, 200)

    def test_success_resets_login_counter(self):
        """Une connexion réussie remet à zéro les échecs de l'identifiant."""
        self.failures('bob', 4)
        self.login_with('bob', 'test-password')
        self.failures('bob', 4)

    def test_unknown_login_and_wrong_password_look_alike(self):
        """Un identifiant inconnu et un mauvais mot de passe donnent la même réponse."""
        known = self.attempt('bob')
        unknown = self.attempt('personne')
        self.assertEqual((known.status_code, known.json), (unknown.status_code, unknown.json))
        self.failures('personne', 4)
        blocked = self.attempt('personne')
        self.failures('bob', 4)
        blocked_known = self.attempt('bob')
        self.assertEqual((blocked.status_code, blocked.json), (blocked_known.status_code, blocked_known.json))
        self.assertEqual(blocked.status_code, 429)

    def test_failures_are_logged_without_secrets(self):
        """Les échecs sont journalisés sans secret."""
        with self.assertLogs(self.app.logger, 'WARNING') as logs:
            self.attempt('bob', 'mot-de-passe-secret')
        text = '\n'.join(logs.output)
        self.assertIn('Échec de connexion', text)
        self.assertNotIn('mot-de-passe-secret', text)
        self.assertNotIn('bob', text)

    def test_stored_keys_do_not_contain_login(self):
        """Les clés stockées ne contiennent pas l'identifiant en clair."""
        self.attempt('bob@exemple.org')
        with self.db() as db:
            keys = list(db.scalars(select(TentativeConnexion.cle)))
        self.assertEqual(len(keys), 2)
        self.assertFalse(any('bob' in key for key in keys))

    def test_old_failures_are_purged(self):
        """Les anciens échecs sont purgés."""
        self.failures('bob', 1)
        self.age_attempts(60)
        self.failures('alice', 1)
        with self.db() as db:
            self.assertEqual(len(list(db.scalars(select(TentativeConnexion)))), 2)

    def test_external_account_limited_too(self):
        """Les comptes extérieurs sont aussi limités."""
        account, _ = self.external_account()
        self.failures('ext@exemple.org', 5)
        self.assertEqual(self.attempt('ext@exemple.org', 'mot-de-passe-solide').status_code, 429)

    def test_oidc_callback_limited_by_ip(self):
        """Le retour OpenID est limité par adresse IP."""
        self.settings['backend']['login_attempts_per_ip'] = 3
        self.app.extensions['settings']['backend']['login_attempts_per_ip'] = 3
        body = {'code': 'x' * 20, 'code_verifier': 'v' * 50}
        with (
            patch('animmalle.oidc.is_enabled', return_value=True),
            patch('animmalle.oidc.exchange_code', return_value={}),
            patch('animmalle.oidc.login_from_claims', side_effect=__import__('animmalle').oidc.InvalidOidcAuth),
        ):
            codes = [self.mutate('post', '/api/auth/oidc/callback', body).status_code for _ in range(4)]
        self.assertEqual(codes, [401, 401, 401, 429])

    def test_heavy_routes_throttled_per_account(self):
        """Les routes coûteuses sont limitées par compte."""
        self.settings['backend']['heavy_requests_per_minute'] = 3
        self.app.extensions['settings']['backend']['heavy_requests_per_minute'] = 3
        created = self.mutate(
            'post',
            '/api/media',
            content_type='multipart/form-data',
            data={'data': json.dumps(self.material_data()), 'file': (io.BytesIO(sample('pdf')), 'a.pdf')},
        )
        key = created.json['id']
        codes = [self.fetch(f'/api/media/{key}/preview').status_code for _ in range(4)]
        self.assertEqual(codes[:3], [200] * 3)
        self.assertEqual(codes[3], 429)
        self.assertIn('Retry-After', self.fetch(f'/api/media/{key}/preview').headers)
        self.login('bob')  # un autre compte n'est pas pénalisé
        self.assertEqual(self.fetch(f'/api/media/{key}/preview').status_code, 200)

    def test_settings_validated(self):
        """Les réglages de limitation invalides sont refusés."""
        for key, value in (
            ('login_attempts_per_login', 0),
            ('login_attempts_per_ip', 'x'),
            ('login_window_minutes', 2000),
            ('heavy_requests_per_minute', 0),
        ):
            self.settings['backend'][key] = value
            self.config_path.write_text(yaml.safe_dump(self.settings))
            with self.assertRaises(ValueError, msg=key):
                load_settings(self.config_path)
            del self.settings['backend'][key]

    def test_defaults(self):
        """Valeurs par défaut des réglages de limitation."""
        self.config_path.write_text(yaml.safe_dump(self.settings))
        backend = load_settings(self.config_path)['backend']
        self.assertEqual(
            (backend['login_attempts_per_login'], backend['login_attempts_per_ip'], backend['login_window_minutes']),
            (5, 20, 15),
        )
        self.assertEqual(backend['heavy_requests_per_minute'], 30)
