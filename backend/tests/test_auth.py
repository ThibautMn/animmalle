"""Tests unitaires de l'accès à l'annuaire (LDAP simulé) et des comptes locaux."""

import unittest
from unittest.mock import MagicMock, patch

import ldap3
from flask import Flask
from werkzeug.exceptions import ServiceUnavailable

from animmalle import auth
from animmalle.auth import PUBLIC_PATHS, authenticate, directory_connection, directory_has, directory_users, lookup_user


def ldap_config(**changes):
    """Configuration LDAP de test.

    Paramètres :
        **changes : valeurs qui remplacent celles par défaut.

    Retourne :
        le dictionnaire de configuration `auth.ldap`.
    """
    cfg = {
        'host': 'annuaire',
        'port': 389,
        'ssl': False,
        'start_tls': True,
        'timeout': 5,
        'user_dn': 'cn={login},dc=x',
        'base_dn': 'dc=x',
        'login_attribute': 'uid',
        'name_attribute': 'cn',
        'group_attribute': 'memberOf',
        'service_bind_dn': 'reader',
        'service_password': 'secret',
    }
    cfg.update(changes)
    return cfg


def entry(name='Alice'):
    """Entrée d'annuaire simulée.

    Paramètres :
        name : nom (attribut `cn`) de l'entrée.

    Retourne :
        un objet simulé qui expose le nom et des groupes vides.
    """
    item = MagicMock()
    item.entry_attributes_as_dict = {'cn': [name], 'memberOf': []}
    item.__getitem__.return_value = name
    return item


class DirectoryTestCase(unittest.TestCase):
    """Base des tests de l'annuaire : application Flask minimale et connexion LDAP simulée."""

    def setUp(self):
        """Prépare un contexte d'application avec une configuration LDAP et une connexion simulée."""
        self.app = Flask(__name__)
        self.auth = {'mode': 'ldap', 'ldap': ldap_config(), 'users': []}
        self.app.extensions['settings'] = {'auth': self.auth}
        context = self.app.app_context()
        context.push()
        self.addCleanup(context.pop)
        patcher = patch('ldap3.Connection')
        self.connection = patcher.start().return_value
        self.addCleanup(patcher.stop)
        for name in ('Server', 'Tls'):
            started = patch(f'ldap3.{name}')
            started.start()
            self.addCleanup(started.stop)
        self.connection.bind.return_value = True
        self.connection.search.return_value = True
        self.connection.entries = [entry()]


class DirectoryConnectionTests(DirectoryTestCase):
    """Tests de `directory_connection` (ouverture, TLS, liaison, fermeture, erreurs)."""

    def test_opens_starts_tls_binds_and_closes(self):
        """La connexion s'ouvre, passe en STARTTLS, se lie puis se ferme."""
        with directory_connection(ldap_config(), 'u', 'p') as connection:
            self.assertIs(connection, self.connection)
        self.connection.open.assert_called_once()
        self.connection.start_tls.assert_called_once()
        self.connection.unbind.assert_called_once()

    def test_no_start_tls_when_ssl_or_disabled(self):
        """Pas de STARTTLS quand SSL est actif ou que STARTTLS est désactivé."""
        for changes in ({'ssl': True}, {'start_tls': False}):
            self.connection.reset_mock()
            with directory_connection(ldap_config(**changes), 'u', 'p'):
                pass
            self.connection.start_tls.assert_not_called()

    def test_tls_failure_is_503_and_closes(self):
        """Un échec TLS donne une erreur 503 et ferme la connexion."""
        self.connection.start_tls.return_value = False
        with self.assertRaises(ServiceUnavailable) as caught:
            with directory_connection(ldap_config(), 'u', 'p'):
                self.fail('corps exécuté')
        self.assertEqual(caught.exception.description, 'Connexion TLS à l’annuaire impossible.')
        self.connection.unbind.assert_called_once()

    def test_refused_bind_is_503_unless_not_strict(self):
        """Une liaison refusée donne un 503, sauf en mode non strict."""
        self.connection.bind.return_value = False
        with self.assertRaises(ServiceUnavailable) as caught:
            with directory_connection(ldap_config(), 'u', 'p'):
                self.fail('corps exécuté')
        self.assertEqual(caught.exception.description, 'Annuaire indisponible.')
        with directory_connection(ldap_config(), 'u', 'p', strict=False) as connection:
            self.assertIsNone(connection)

    def test_errors_in_body_become_503(self):
        """Les erreurs survenues dans le corps du `with` deviennent des 503."""
        for error in (ldap3.core.exceptions.LDAPSocketOpenError('x'), OSError('x'), ValueError('x')):
            with self.assertRaises(ServiceUnavailable):
                with directory_connection(ldap_config(), 'u', 'p'):
                    raise error

    def test_unbind_failure_is_ignored(self):
        """Un échec à la fermeture de la connexion est ignoré."""
        self.connection.unbind.side_effect = ldap3.core.exceptions.LDAPSocketSendError('fermé')
        with directory_connection(ldap_config(), 'u', 'p'):
            pass


class DirectoryCallsTests(DirectoryTestCase):
    """Tests des appels à l'annuaire (authentification, recherche, autocomplétion)."""

    def test_authenticate_bind_refused_is_none(self):
        """Une liaison refusée lors de l'authentification donne None."""
        self.assertEqual(authenticate('alice', 'ok'), {'name': 'Alice', 'groups': []})
        self.connection.bind.return_value = False
        self.assertIsNone(authenticate('alice', 'mauvais'))

    def test_lookup_user_uses_service_account_and_503_on_refused_bind(self):
        """La recherche d'un compte passe par le compte de lecture ; une liaison refusée donne un 503."""
        self.assertEqual(lookup_user('alice'), {'name': 'Alice', 'groups': []})
        with patch('ldap3.Connection') as factory:
            factory.return_value.bind.return_value = False
            with self.assertRaises(ServiceUnavailable):
                lookup_user('alice')
            self.assertEqual(factory.call_args.kwargs['user'], 'reader')

    def test_directory_has_results(self):
        """`directory_has` distingue résultat présent, absent et réponse non fiable."""
        self.assertTrue(directory_has('email', 'a@x.org'))
        self.connection.search.return_value = False
        self.connection.result = {'result': 0}
        self.assertFalse(directory_has('email', 'a@x.org'))
        self.connection.result = {'result': 4}
        self.assertTrue(directory_has('name', 'Alice'))
        self.connection.result = {'result': 1}
        with self.assertRaises(ServiceUnavailable):
            directory_has('name', 'Alice')

    def test_directory_has_requires_service_account(self):
        """`directory_has` exige un compte de lecture configuré."""
        self.auth['ldap'] = ldap_config(service_bind_dn='')
        with self.assertRaises(ServiceUnavailable):
            directory_has('email', 'a@x.org')

    def test_directory_users(self):
        """L'autocomplétion interroge l'annuaire avec un filtre échappé, ou renvoie None sans compte de lecture."""
        self.assertEqual(directory_users('al'), ['Alice'])
        self.assertEqual(self.connection.search.call_args.args[1], '(cn=al*)')
        self.auth['ldap'] = ldap_config(service_password='')
        self.assertIsNone(directory_users('al'))
        self.auth['ldap'] = ldap_config()
        self.connection.search.return_value = False
        self.connection.result = {'result': 1}
        with self.assertRaises(ServiceUnavailable):
            directory_users('al')


class LocalAccountsTests(DirectoryTestCase):
    """Tests de l'authentification par comptes locaux."""

    def setUp(self):
        """Configure deux comptes locaux dans le contexte d'application."""
        super().setUp()
        from werkzeug.security import generate_password_hash

        self.auth.update(
            mode='local',
            users=[
                {
                    'login': 'eva',
                    'password_hash': generate_password_hash('bon'),
                    'name': 'Eva',
                    'groups': ['g'],
                    'email': 'eva@x.org',
                }
            ],
        )

    def test_authenticate_and_lookup(self):
        """Authentification par mot de passe et recherche sans mot de passe d'un compte local."""
        expected = {'name': 'Eva', 'groups': ['g'], 'email': 'eva@x.org'}
        self.assertEqual(authenticate('eva', 'bon'), expected)
        self.assertIsNone(authenticate('eva', 'mauvais'))
        self.assertIsNone(authenticate('autre', 'bon'))
        self.assertEqual(lookup_user('eva'), expected)
        self.assertIsNone(lookup_user('autre'))

    def test_local_password_hash_checked_once_whether_login_exists_or_not(self):
        """Un seul hachage est vérifié, que l'identifiant existe ou non."""
        from werkzeug.security import check_password_hash as real

        for login in ('eva', 'autre'):
            with patch('animmalle.auth.check_password_hash', side_effect=real) as check:
                self.assertIsNone(authenticate(login, 'mauvais'))
                self.assertEqual(check.call_count, 1)
        with patch('animmalle.auth.check_password_hash', side_effect=real) as check:
            self.assertIsNotNone(lookup_user('eva'))
            check.assert_not_called()
        self.connection.bind.assert_not_called()


class PublicPathsTests(unittest.TestCase):
    """Tests de la liste des routes accessibles sans session."""

    def test_public_paths_are_immutable_api_paths(self):
        """La liste des routes publiques est immuable et ne contient que des routes d'authentification."""
        self.assertIsInstance(auth.PUBLIC_PATHS, frozenset)
        self.assertTrue(all(path.startswith('/api/auth/') for path in PUBLIC_PATHS))


if __name__ == '__main__':
    unittest.main()
