"""Sessions : révocation à la déconnexion, durée absolue, relecture des groupes dans l'annuaire."""

import time
from unittest.mock import patch

from base import ApiTestCase
from sqlalchemy import select

from animmalle.models import SessionRevoquee


class SessionTests(ApiTestCase):
    """Tests des sessions : révocation, durée absolue et relecture des groupes."""

    def cookie(self):
        """Cookie de session du client de test.

        Retourne :
            le cookie `animmalle_session`.
        """
        return self.client.get_cookie('animmalle_session')

    def replay(self, cookie):
        """Rejoue un cookie de session depuis un autre client.

        Paramètres :
            cookie : cookie de session à rejouer.

        Retourne :
            la réponse à une requête authentifiée par ce cookie.
        """
        other = self.app.test_client()
        other.set_cookie('animmalle_session', cookie.value, domain=cookie.domain or 'localhost')
        return other.get('/api/animations')

    def age_session(self, seconds):
        """Antidate la connexion de la session courante (cookie signé relu puis réécrit).

        Paramètres :
            seconds : durée à retrancher à la date de connexion.

        Retourne :
            rien.
        """
        with self.client.session_transaction() as data:
            data['user']['auth_time'] -= seconds
            data['user']['checked'] -= seconds

    def test_logout_revokes_a_replayed_cookie(self):
        """La déconnexion révoque un cookie rejoué."""
        stolen = self.cookie()
        self.assertEqual(self.replay(stolen).status_code, 200)
        self.assertEqual(self.mutate('post', '/api/auth/logout').status_code, 204)
        self.assertEqual(self.replay(stolen).status_code, 401)
        with self.db() as db:
            self.assertEqual(len(db.scalars(select(SessionRevoquee)).all()), 1)

    def test_logout_keeps_other_sessions_of_the_same_account(self):
        """La déconnexion conserve les autres sessions du même compte."""
        other = self.app.test_client()
        token = other.get('/api/auth/session').json['csrf_token']
        other.post(
            '/api/auth/login', json={'login': 'alice', 'password': 'test-password'}, headers={'X-CSRF-Token': token}
        )
        self.mutate('post', '/api/auth/logout')
        self.assertEqual(other.get('/api/animations').status_code, 200)

    def test_absolute_duration_ends_an_active_session(self):
        """La durée absolue met fin à une session active."""
        self.assertEqual(self.client.get('/api/animations').status_code, 200)
        self.age_session(168 * 3600 + 5)
        self.assertEqual(self.client.get('/api/animations').status_code, 401)
        self.assertIsNone(self.client.get('/api/auth/session').json['user'])

    def test_session_without_new_fields_requires_new_login(self):
        """Une session émise avant les champs récents exige une nouvelle connexion."""
        with self.client.session_transaction() as data:
            del data['user']['sid']
        self.assertEqual(self.client.get('/api/animations').status_code, 401)

    def test_revoked_rows_are_purged_after_expiry(self):
        """Les sessions révoquées sont purgées après expiration."""
        with self.db() as db:
            db.add(SessionRevoquee(sid='vieux', expire=self.expired()))
            db.commit()
        self.mutate('post', '/api/auth/logout')
        with self.db() as db:
            self.assertEqual([row.sid for row in db.scalars(select(SessionRevoquee))].count('vieux'), 0)

    @staticmethod
    def expired():
        """Date d'expiration ancienne, utilisée pour des sessions révoquées.

        Retourne :
            un `datetime` du passé.
        """
        from datetime import datetime, timedelta

        return datetime(2020, 1, 1) + timedelta(days=1)

    def test_groups_are_revalidated_and_admin_rights_withdrawn(self):
        """Les groupes sont relus et les droits retirés dans l'annuaire s'appliquent."""
        self.login('admin')
        self.assertTrue(self.client.get('/api/auth/session').json['can_edit_thesaurus'])
        # Les droits du thésaurus viennent des groupes de la session : retirés dans l'annuaire, ils tombent.
        for user in self.app.extensions['settings']['auth']['users']:
            if user['login'] == 'admin':
                user['groups'] = []
        # Avant la période, les groupes de la session sont conservés.
        self.assertTrue(self.client.get('/api/auth/session').json['can_edit_thesaurus'])
        with self.client.session_transaction() as data:
            data['user']['checked'] = int(time.time()) - 16 * 60
        # `admin` a été créé par l'annuaire local : relecture effective.
        self.assertFalse(self.client.get('/api/auth/session').json['can_edit_thesaurus'])

    def test_account_removed_from_directory_closes_session(self):
        """Un compte disparu de l'annuaire voit sa session fermée."""
        self.login('bob')
        auth = self.app.extensions['settings']['auth']
        auth['users'] = [user for user in auth['users'] if user['login'] != 'bob']
        with self.client.session_transaction() as data:
            data['user']['checked'] = int(time.time()) - 16 * 60
        self.assertEqual(self.client.get('/api/animations').status_code, 401)

    def test_directory_outage_keeps_session_groups(self):
        """Une panne de l'annuaire conserve les groupes de la session."""
        from werkzeug.exceptions import ServiceUnavailable

        self.login('admin')
        with self.client.session_transaction() as data:
            data['user']['checked'] = int(time.time()) - 16 * 60
        with patch('animmalle.auth.lookup_user', side_effect=ServiceUnavailable()):
            self.assertTrue(self.client.get('/api/auth/session').json['can_edit_thesaurus'])
        with self.client.session_transaction() as data:
            self.assertGreater(data['user']['checked'], time.time() - 60)

    def test_configuration_validation(self):
        """Validation des durées de session dans la configuration."""
        from animmalle.config import load_settings

        self.settings['backend']['session_absolute_hours'] = 12
        self.config_path.write_text(__import__('yaml').safe_dump(self.settings))
        with self.assertRaises(ValueError):
            load_settings(self.config_path)
