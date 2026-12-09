"""Comptes, rôles, sessions, CSRF, OIDC et LDAP (via l'API)."""

import copy
from datetime import datetime
from unittest.mock import MagicMock, patch

import yaml
from base import ROOT, ApiTestCase
from sqlalchemy import select

from animmalle.config import load_settings
from animmalle.models import Utilisateur


class AuthApiTests(ApiTestCase):
    """Tests de l'API d'authentification, des comptes extérieurs, d'OpenID et de l'annuaire LDAP."""

    def test_directory_users_start_as_animators_and_roles_apply_immediately(self):
        """Les personnes de l'annuaire débutent animateurs ; un changement de rôle est immédiat."""
        session_data = self.client.get('/api/auth/session').json
        self.assertEqual((session_data['role'], session_data['is_admin']), ('animateur', False))
        self.assertEqual(self.client.get('/api/accounts').status_code, 403)
        self.assertEqual(
            self.mutate(
                'put', f'/api/accounts/{self.account_id("alice")}/role', {'role': 'administrateur'}
            ).status_code,
            403,
        )
        self.login('admin')
        items = {item['nom']: item for item in self.client.get('/api/accounts').json['items']}
        self.assertEqual(
            (items['alice']['organisme'], items['alice']['role'], items['alice']['externe']),
            ('PNC', 'animateur', False),
        )
        self.assertTrue(items['admin']['role_impose'])
        alice, admin = items['alice']['id'], items['admin']['id']
        self.assertEqual(self.mutate('put', f'/api/accounts/{admin}/role', {'role': 'visiteur'}).status_code, 409)
        self.assertEqual(self.mutate('delete', f'/api/accounts/{alice}').status_code, 409)
        self.assertEqual(
            self.mutate(
                'put', f'/api/accounts/{alice}', {'nom': 'x', 'email': 'x@y.fr', 'role': 'visiteur'}
            ).status_code,
            409,
        )
        self.assertEqual(self.mutate('post', f'/api/accounts/{alice}/password-reset').status_code, 409)
        other = self.client.application.test_client()
        token = other.get('/api/auth/session').json['csrf_token']
        token = other.post(
            '/api/auth/login', json={'login': 'alice', 'password': 'test-password'}, headers={'X-CSRF-Token': token}
        ).json['csrf_token']
        self.assertEqual(self.mutate('put', f'/api/accounts/{alice}/role', {'role': 'administrateur'}).status_code, 200)
        promoted = other.get('/api/auth/session').json
        self.assertEqual((promoted['is_admin'], promoted['can_edit_thesaurus']), (True, True))
        self.assertEqual(other.get('/api/accounts').status_code, 200)
        self.mutate('put', f'/api/accounts/{alice}/role', {'role': 'visiteur'})
        self.assertEqual(
            other.post('/api/animations', json=self.animation_data(), headers={'X-CSRF-Token': token}).status_code, 403
        )
        # Les droits sont conservés d'une connexion à l'autre.
        self.login('alice')
        self.assertEqual(self.client.get('/api/auth/session').json['role'], 'visiteur')

    def test_visitor_can_only_read_and_download(self):
        """Un visiteur peut seulement consulter et télécharger."""
        key = self.create_animation()['id']
        self.login('admin')
        self.mutate('post', f'/api/animations/{key}/validate')
        self.external_account(role='visiteur')
        self.login_with('ext@exemple.org', 'mot-de-passe-solide')
        self.assertEqual(self.client.get('/api/animations').json['total'], 1)
        self.assertEqual(self.client.get(f'/api/animations/{key}/download').status_code, 200)
        for method, path in (
            ('post', '/api/animations'),
            ('post', f'/api/animations/{key}/comments'),
            ('post', '/api/outils'),
            ('post', '/api/media'),
            ('post', '/api/taxhub/import'),
            ('put', f'/api/animations/{key}'),
            ('delete', f'/api/animations/{key}'),
        ):
            self.assertEqual(self.mutate(method, path, {}).status_code, 403, path)
        self.assertEqual(self.mutate('post', '/api/auth/logout').status_code, 204)

    def test_animator_edits_only_own_media_and_tools(self):
        """Un animateur ne modifie que ses propres médias et outils."""
        media = self.mutate('post', '/api/media', {'nom': 'Photo', 'fk_type_mat_id': 6})
        self.assertEqual(media.status_code, 201, media.json)
        outil = self.mutate('post', '/api/outils', {'nom': 'Jeu', 'fk_type_outil_id': 7})
        self.assertEqual(outil.status_code, 201, outil.json)
        self.assertTrue(media.json['can_edit'] and outil.json['can_edit'])
        for kind, item, body in (
            ('media', media.json, {'nom': 'Photo 2', 'fk_type_mat_id': 6}),
            ('outils', outil.json, {'nom': 'Jeu 2', 'fk_type_outil_id': 7}),
        ):
            path = f'/api/{kind}/{item["id"]}'
            self.login('bob')
            self.assertFalse(self.client.get(path).json['can_edit'])
            self.assertEqual(self.mutate('put', path, body).status_code, 403)
            self.login('alice')
            self.assertEqual(self.mutate('put', path, body).status_code, 200)
            self.assertEqual(self.mutate('delete', path).status_code, 403)
            self.login('admin')
            self.assertEqual(self.mutate('delete', path).status_code, 204)

    def test_external_account_creation_and_password_links(self):
        """Création d'un compte extérieur et liens de définition du mot de passe."""
        self.settings['auth']['users'][1]['email'] = 'Alice@pnc.fr'
        self.app.extensions['settings']['auth']['users'][1]['email'] = 'Alice@pnc.fr'
        self.login('admin')
        check = self.client.get('/api/accounts/check-email?email=alice@PNC.fr').json
        self.assertFalse(check['available'])
        self.assertIn('LDAP', check['message'])
        data = {'nom': 'Autre', 'email': 'alice@pnc.fr', 'role': 'animateur'}
        self.assertIn('email', self.mutate('post', '/api/accounts', data).json['error']['fields'])
        self.assertIn(
            'nom',
            self.mutate('post', '/api/accounts', {**data, 'nom': 'Alice', 'email': 'a@b.fr'}).json['error']['fields'],
        )
        self.assertFalse(self.client.get('/api/accounts/check-email?email=faux').json['available'])
        self.assertEqual(self.mutate('post', '/api/accounts', {**data, 'mot_de_passe': 'x'}).status_code, 422)
        account, token = self.external_account(email='Ext@Exemple.org', password=None)
        self.assertEqual(
            (account['organisme'], account['email'], account['mail'], account['actif']),
            ('Extérieur', 'ext@exemple.org', 'sent', False),
        )
        self.assertNotIn('mot_de_passe', account)
        self.assertFalse(self.client.get('/api/accounts/check-email?email=ext@exemple.org').json['available'])
        self.assertTrue(
            self.client.get(f'/api/accounts/check-email?email=ext@exemple.org&id={account["id"]}').json['available']
        )
        self.assertEqual(
            self.mutate('post', '/api/accounts', {**data, 'nom': 'Doublon', 'email': 'EXT@exemple.org'}).status_code,
            422,
        )
        self.assertEqual(
            self.mutate('post', '/api/auth/password/reset', {'token': token, 'password': 'court'}).status_code, 422
        )
        body = {'token': token, 'password': 'mot-de-passe-solide'}
        self.assertEqual(self.mutate('post', '/api/auth/password/reset', body).status_code, 204)
        self.assertEqual(self.mutate('post', '/api/auth/password/reset', body).status_code, 400)
        self.login_with('ext@exemple.org', 'mauvais', 401)
        self.assertEqual(self.login_with('EXT@exemple.org', 'mot-de-passe-solide').json['role'], 'animateur')
        key = self.create_animation()['id']
        external = self.client
        # Modification : le nom suit les animations ; la réinitialisation ferme les sessions ouvertes.
        self.client = self.app.test_client()
        self.login('admin')
        update = {'nom': 'Eva Nouveau', 'email': 'eva@exemple.org', 'role': 'animateur'}
        self.assertEqual(self.mutate('put', f'/api/accounts/{account["id"]}', update).status_code, 200)
        self.assertEqual(external.get(f'/api/animations/{key}').json['auteurs'], 'Eva Nouveau')
        self.assertIn('Eva Nouveau', self.client.get('/api/users?q=eva').json['items'])
        with patch('animmalle.notifications.send', return_value='sent') as send:
            self.assertEqual(
                self.mutate('post', f'/api/accounts/{account["id"]}/password-reset').json, {'mail': 'sent'}
            )
        self.assertEqual(send.call_args.args[0], ['eva@exemple.org'])
        token = send.call_args.args[2].split('/mot-de-passe#')[1].split()[0]
        self.assertEqual(external.get('/api/animations').status_code, 200)
        self.assertEqual(
            self.mutate(
                'post', '/api/auth/password/reset', {'token': token, 'password': 'un-autre-mot-de-passe'}
            ).status_code,
            204,
        )
        self.assertEqual(external.get('/api/animations').status_code, 401)
        self.assertEqual(self.mutate('delete', f'/api/accounts/{account["id"]}').status_code, 204)
        self.login_with('eva@exemple.org', 'un-autre-mot-de-passe', 401)

    def test_forgot_password_and_expired_link(self):
        """« Mot de passe oublié » et lien expiré."""
        account, token = self.external_account(password=None)
        with self.db() as db:
            item = db.get(Utilisateur, account['id'])
            item.jeton_expiration = item.jeton_envoi = datetime(2000, 1, 1)
            db.commit()
        self.assertEqual(
            self.mutate(
                'post', '/api/auth/password/reset', {'token': token, 'password': 'mot-de-passe-solide'}
            ).status_code,
            400,
        )
        self.mutate('post', '/api/auth/logout')
        self.token = self.client.get('/api/auth/session').json['csrf_token']
        with patch('animmalle.notifications.Thread') as thread:
            known = self.mutate('post', '/api/auth/password/forgot', {'email': 'EXT@exemple.org'})
            again = self.mutate('post', '/api/auth/password/forgot', {'email': 'ext@exemple.org'})
            unknown = self.mutate('post', '/api/auth/password/forgot', {'email': 'inconnu@exemple.org'})
            directory = self.mutate('post', '/api/auth/password/forgot', {'email': 'alice'})
        self.assertEqual(
            {(r.status_code, r.json['mail_enabled']) for r in (known, again, unknown, directory)}, {(200, False)}
        )
        thread.assert_called_once()

    def test_external_login_in_only_oidc_mode_and_directory_takeover(self):
        """Connexion d'un compte extérieur en mode OpenID seul et reprise du compte par l'annuaire."""
        self.external_account(role='visiteur')
        self.enable_oidc(only=True)
        self.login_with('ext@exemple.org', 'mot-de-passe-solide')
        from unittest import mock

        with (
            mock.patch('animmalle.oidc.exchange_code', return_value={'preferred_username': 'bob'}),
            mock.patch(
                'animmalle.api.auth.lookup_user',
                return_value={'name': 'Eva Externe', 'groups': [], 'email': 'ext@exemple.org'},
            ),
        ):
            self.token = self.client.get('/api/auth/session').json['csrf_token']
            response = self.mutate('post', '/api/auth/oidc/callback', {'code': 'c', 'code_verifier': 'v' * 43})
        # Même adresse : le compte extérieur devient un compte de l'annuaire, animateur, sans mot de passe local.
        self.assertEqual(response.json['role'], 'animateur')
        with self.db() as db:
            item = db.scalar(select(Utilisateur).where(Utilisateur.email == 'ext@exemple.org'))
            self.assertEqual((item.origine, item.identifiant, item.mot_de_passe), ('annuaire', 'bob', None))

    def test_ldap_email_lookup_for_external_accounts(self):
        """Recherche de l'adresse dans l'annuaire lors de la création d'un compte extérieur."""
        from werkzeug.exceptions import ServiceUnavailable

        from animmalle.auth import directory_has

        config = yaml.safe_load((ROOT / 'installation/config_principal.example.yaml').read_text())['auth']
        with self.app.app_context(), patch('ldap3.Connection') as factory, patch('ldap3.Server'), patch('ldap3.Tls'):
            self.app.extensions['settings']['auth'] = config
            with self.assertRaises(ServiceUnavailable):
                directory_has('email', 'a@b.fr')
            config['ldap'].update(service_bind_dn='reader', service_password='test-service-pw')
            connection = factory.return_value
            connection.bind.return_value = True
            connection.search.return_value = True
            connection.entries = [MagicMock()]
            self.assertTrue(directory_has('email', 'a*@b.fr'))
            self.assertEqual(connection.search.call_args.args[1], r'(mail=a\2a@b.fr)')
            connection.search.return_value = False
            connection.result = {'result': 0}
            self.assertFalse(directory_has('email', 'a@b.fr'))
            connection.result = {'result': 1}
            with self.assertRaises(ServiceUnavailable):
                directory_has('email', 'a@b.fr')

    def test_session_csrf_cors_and_logout(self):
        """Session, jeton CSRF, CORS et déconnexion."""
        self.assertEqual(self.client.post('/api/animations', json=self.animation_data()).status_code, 403)
        response = self.client.get('/api/animations', headers={'Origin': 'http://front.test'})
        self.assertEqual(response.headers['Access-Control-Allow-Origin'], 'http://front.test')
        self.assertEqual(response.headers['Access-Control-Expose-Headers'], 'Content-Disposition')
        self.assertEqual(self.client.get('/api/animations', headers={'Origin': 'http://evil.test'}).status_code, 403)
        response = self.mutate('post', '/api/auth/logout')
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.client.get('/api/animations').status_code, 401)
        self.assertEqual(self.client.get('/api/auth/session').status_code, 200)

    def test_oidc_disabled_by_default(self):
        """OpenID est désactivé par défaut."""
        self.assertEqual(
            self.client.get('/api/auth/oidc/config').json,
            {'enabled': False, 'provider': 'OpenID', 'only': False, 'authorization_origin': None, 'allow_http': False},
        )
        self.assertEqual(
            self.client.get('/api/auth/oidc/authorize?state=abcdefgh&code_challenge=' + 'a' * 43).status_code, 400
        )

    def test_oidc_login_flow_and_only_mode(self):
        """Déroulement de la connexion OpenID et mode « OpenID seul »."""
        from unittest import mock

        self.enable_oidc(only=True)
        with mock.patch('animmalle.oidc.discovery', return_value={'authorization_endpoint': 'http://idp.test:8080/a'}):
            config = self.client.get('/api/auth/oidc/config').json
        self.assertEqual(config['authorization_origin'], 'http://idp.test:8080')
        self.assertEqual(
            {key: config[key] for key in ('enabled', 'provider', 'only')},
            {'enabled': True, 'provider': 'Échange', 'only': True},
        )
        with mock.patch('animmalle.oidc.discovery', side_effect=OSError):
            self.assertIsNone(self.client.get('/api/auth/oidc/config').json['authorization_origin'])
        # le formulaire est refusé, même avec de bons identifiants
        self.assertEqual(
            self.mutate('post', '/api/auth/login', {'login': 'alice', 'password': 'test-password'}).status_code, 403
        )
        discovery = {'authorization_endpoint': 'http://idp.test/authorize'}
        with mock.patch('animmalle.oidc.discovery', return_value=discovery):
            url = self.client.get('/api/auth/oidc/authorize?state=abcdefgh&code_challenge=' + 'a' * 43).json['url']
            self.assertIn('code_challenge_method=S256', url)
            self.assertIn('redirect_uri=http%3A%2F%2Ffront.test%2Foidc', url)
            self.assertNotIn('prompt=none', url)
            silent = self.client.get(
                '/api/auth/oidc/authorize?silent=1&state=abcdefgh&code_challenge=' + 'a' * 43
            ).json['url']
            self.assertIn('prompt=none', silent)
            self.assertEqual(
                self.client.get('/api/auth/oidc/authorize?state=abcdefgh&code_challenge=court').status_code, 400
            )
        body = {'code': 'c', 'code_verifier': 'v' * 43}
        self.assertEqual(self.mutate('post', '/api/auth/oidc/callback', {'code': 'c'}).status_code, 400)
        with mock.patch('animmalle.oidc.exchange_code', return_value={'preferred_username': 'inconnu'}):
            self.assertEqual(self.mutate('post', '/api/auth/oidc/callback', body).status_code, 403)
        with mock.patch(
            'animmalle.oidc.exchange_code', return_value={'preferred_username': 'admin', 'email': 'alice@x'}
        ):
            response = self.mutate('post', '/api/auth/oidc/callback', body)
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(response.json['user']['name'], 'admin')
        self.assertTrue(response.json['is_admin'])
        self.assertEqual(self.client.get('/api/animations').status_code, 200)

    def test_oidc_with_password_form_still_allowed(self):
        """Le formulaire à mot de passe reste permis quand OpenID n'est pas exclusif."""
        self.enable_oidc(only=False)
        self.assertFalse(self.client.get('/api/auth/oidc/config').json['only'])
        self.login('alice')

    def test_login_invalid_and_session_rotation(self):
        """Identifiants invalides refusés et renouvellement de la session à la connexion."""
        previous = self.token
        self.assertEqual(self.mutate('post', '/api/auth/login', {'login': 'alice', 'password': 'bad'}).status_code, 401)
        self.login('bob')
        self.assertNotEqual(previous, self.token)
        self.assertEqual(self.client.post('/api/auth/logout', headers={'X-CSRF-Token': previous}).status_code, 403)

    def test_ldap_bind_filter_groups_and_directory(self):
        """Liaison LDAP, filtre de recherche, groupes et autocomplétion."""
        from animmalle.auth import authenticate

        config = yaml.safe_load((ROOT / 'installation/config_principal.example.yaml').read_text())['auth']
        original_auth = self.app.extensions['settings']['auth']
        self.app.extensions['settings']['auth'] = config
        entry = MagicMock()
        entry.entry_attributes_as_dict = {
            'cn': ['Alice Nom'],
            'memberOf': ['CN=Administrateurs,OU=Groupes,DC=example,DC=org'],
        }
        with self.app.app_context(), patch('ldap3.Connection') as factory:
            connection = factory.return_value
            connection.bind.return_value = True
            connection.search.return_value = True
            connection.entries = [entry]
            user = authenticate('alice*)(cn=*)', 'test')
            self.assertEqual(user, {'name': 'Alice Nom', 'groups': ['Administrateurs']})
            ldap_filter = connection.search.call_args.args[1]
            self.assertIn(r'\2a', ldap_filter)
            connection.unbind.assert_called_once()
            connection.bind.return_value = False
            self.assertIsNone(authenticate('alice', 'bad'))
        self.app.extensions['settings']['auth'] = original_auth
        self.assertEqual(self.client.get('/api/users?q=al').status_code, 403)
        self.login('admin')
        response = self.client.get('/api/users?q=al')
        self.assertEqual(response.json['items'], ['alice'])
        self.assertEqual(self.client.get('/api/users?q=a').status_code, 422)

    def test_ldap_without_tls_authentication_and_directory(self):
        """Authentification LDAP sans chiffrement lorsque la dérogation est activée."""
        from animmalle.auth import authenticate, directory_users

        config = yaml.safe_load((ROOT / 'installation/config_principal.example.yaml').read_text())['auth']
        config['ldap'].update(
            ssl=False,
            start_tls=False,
            allow_plaintext=True,
            port=389,
            service_bind_dn='reader',
            service_password='test-service-pw',
        )
        self.app.extensions['settings']['auth'] = config
        entry = MagicMock()
        entry.entry_attributes_as_dict = {'cn': ['Alice'], 'memberOf': []}
        entry.__getitem__.return_value = 'Alice'
        with (
            self.app.app_context(),
            patch('ldap3.Connection') as factory,
            patch('ldap3.Server') as server,
            patch('ldap3.Tls') as tls,
        ):
            connection = factory.return_value
            connection.bind.return_value = True
            connection.search.return_value = True
            connection.entries = [entry]
            self.assertEqual(authenticate('alice', 'test'), {'name': 'Alice', 'groups': []})
            self.assertEqual(directory_users('al'), ['Alice'])
            connection.start_tls.assert_not_called()
            tls.assert_not_called()
            self.assertEqual(connection.bind.call_count, 2)
            for call in server.call_args_list:
                self.assertFalse(call.kwargs['use_ssl'])
                self.assertIsNone(call.kwargs['tls'])

    def test_ldap_start_tls_configuration_validation(self):
        """Validation de la configuration `start_tls`."""
        settings = copy.deepcopy(self.settings)
        settings['auth'] = yaml.safe_load((ROOT / 'installation/config_principal.example.yaml').read_text())['auth']
        for value in (True, False):
            settings['auth']['ldap']['start_tls'] = value
            self.config_path.write_text(yaml.safe_dump(settings))
            self.assertIs(load_settings(self.config_path)['auth']['ldap']['start_tls'], value)
        settings['auth']['ldap']['start_tls'] = 'false'
        self.config_path.write_text(yaml.safe_dump(settings))
        with self.assertRaisesRegex(ValueError, 'start_tls'):
            load_settings(self.config_path)
        del settings['auth']['ldap']['start_tls']
        self.config_path.write_text(yaml.safe_dump(settings))
        load_settings(self.config_path)

    def test_ldap_tls_failure_survives_unbind_failure(self):
        """Un échec TLS reste un 503 même si la fermeture de la connexion échoue."""
        import ldap3
        from werkzeug.exceptions import ServiceUnavailable

        from animmalle.auth import authenticate, directory_users

        config = yaml.safe_load((ROOT / 'installation/config_principal.example.yaml').read_text())['auth']
        config['ldap'].update(ssl=False, service_bind_dn='reader', service_password='test-service-pw')
        self.app.extensions['settings']['auth'] = config
        with self.app.app_context(), patch('ldap3.Connection') as factory:
            connection = factory.return_value
            connection.start_tls.side_effect = ldap3.core.exceptions.LDAPStartTLSError('certificate failure')
            connection.unbind.side_effect = ldap3.core.exceptions.LDAPSocketSendError('socket closed')
            for operation in (lambda: authenticate('alice', 'test'), lambda: directory_users('al')):
                with self.assertRaises(ServiceUnavailable):
                    operation()
            connection.bind.assert_not_called()

    def test_ldap_custom_ca_preserves_certificate_validation(self):
        """Une autorité de certification personnalisée conserve la validation du certificat."""
        import ssl

        from animmalle.auth import directory_tls

        with patch('ldap3.Tls') as tls:
            directory_tls({'ca_certs_file': '/test/authority.pem'})
            tls.assert_called_once_with(validate=ssl.CERT_REQUIRED, ca_certs_file='/test/authority.pem')

    def test_ldap_plaintext_and_weak_secrets_refused(self):
        """La configuration LDAP en clair ou à secret faible est refusée."""
        example = yaml.safe_load((ROOT / 'installation/config_principal.example.yaml').read_text())['auth']

        def check(message, **ldap):
            """Charge une configuration LDAP modifiée et vérifie l'erreur attendue.

            Paramètres :
                message : fragment du message d'erreur attendu (None = la configuration doit être acceptée).
                **ldap : valeurs LDAP qui remplacent celles de l'exemple.

            Retourne :
                la configuration chargée si `message` est None, sinon rien.
            """
            settings = copy.deepcopy(self.settings)
            settings['auth'] = copy.deepcopy(example)
            settings['auth']['ldap'].update(ldap)
            self.config_path.write_text(yaml.safe_dump(settings))
            if message is None:
                return load_settings(self.config_path)
            with self.assertRaisesRegex(ValueError, message):
                load_settings(self.config_path)

        check('en clair', ssl=False, start_tls=False)
        check('allow_plaintext', allow_plaintext='oui')
        with self.assertLogs('animmalle.config', 'WARNING'):
            check(None, ssl=False, start_tls=False, allow_plaintext=True)
        check(None, ssl=False, start_tls=True)
        check('service_password', service_bind_dn='reader', service_password='court')
        check('service_password', service_bind_dn='reader', service_password='REMPLACER-par-un-vrai')
        check(None, service_bind_dn='reader', service_password='un-vrai-mot-de-passe')
