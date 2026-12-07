"""Workflows réels via client Flask, SQLite éphémère ou schéma PostgreSQL annulé."""
import copy
from datetime import datetime
import hashlib
import importlib.util
import io
import shutil
import subprocess
import json
import os
import re
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4
from zipfile import ZipFile
from unittest.mock import patch, MagicMock
from urllib.error import URLError

import yaml
from sqlalchemy import create_engine, event, select, func, text
from sqlalchemy.orm import sessionmaker
from werkzeug.security import generate_password_hash

from animmalle import create_app, richmail, search
from animmalle.config import load_database_url, load_settings
from animmalle.models import APPLICATION_TABLES, Base, TaxonMedia, Thesaurus, Sequence, Utilisateur

ROOT = Path(__file__).resolve().parents[2]


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password_hash = generate_password_hash('test-password')
        if os.environ.get('ANIMMALLE_TEST_POSTGRES') == '1':
            cls.original_snapshot = cls.public_snapshot()

    @classmethod
    def public_snapshot(cls):
        engine = create_engine(load_database_url(), hide_parameters=True)
        try:
            with engine.connect() as connection, connection.begin():
                connection.execute(text('SET TRANSACTION READ ONLY'))
                digest = hashlib.sha256()
                for name in sorted(set(Base.metadata.tables) - APPLICATION_TABLES):
                    rows = connection.execute(text(f'SELECT * FROM public.{name} ORDER BY id')).all()
                    digest.update(json.dumps([list(row) for row in rows], default=str, ensure_ascii=False).encode())
                schemas = connection.execute(text("SELECT schema_name FROM information_schema.schemata WHERE schema_name LIKE 'test_api_%' ORDER BY schema_name")).scalars().all()
                return digest.hexdigest(), schemas
        finally:
            engine.dispose()

    @classmethod
    def tearDownClass(cls):
        if os.environ.get('ANIMMALLE_TEST_POSTGRES') == '1':
            if cls.public_snapshot() != cls.original_snapshot:
                raise AssertionError('Les données publiques ou les schémas temporaires ont changé.')

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        settings = yaml.safe_load((ROOT / 'installation/config_principal.example.yaml').read_text())
        settings['backend'].update(secret_key='x' * 64, cookie_secure=False)
        settings['public'] = {'frontend_url': 'http://front.test', 'api_url': 'http://api.test'}
        settings['auth'] = {'mode': 'local', 'admin_groups': ['admin'], 'users': [
            {'login': name, 'name': name, 'groups': ['admin'] if name == 'admin' else [], 'password_hash': self.password_hash}
            for name in ('admin', 'alice', 'bob')]}
        settings['paths'] = {key: str(root / key) for key in (*settings['paths'], 'banners')}
        self.config_path = root / 'config.yaml'
        self.config_path.write_text(yaml.safe_dump(settings))
        self.settings = settings
        self.connection = None
        if os.environ.get('ANIMMALLE_TEST_POSTGRES') == '1':
            engine = create_engine(load_database_url(), hide_parameters=True)
            self.addCleanup(engine.dispose)
            self.connection = engine.connect()
            self.addCleanup(self.connection.close)
            transaction = self.connection.begin()
            self.addCleanup(transaction.rollback)
            schema = 'test_api_' + uuid4().hex
            self.connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            self.connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
            # Migration réelle dans un schéma isolé, jamais dans public.
            from alembic.migration import MigrationContext
            from alembic.operations import Operations
            spec = importlib.util.spec_from_file_location('initial_api_test', ROOT / 'backend/migrations/versions/0001_initial.py')
            migration = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(migration)
            migration.op = Operations(MigrationContext.configure(self.connection))
            migration.upgrade()
            spec = importlib.util.spec_from_file_location('taxon_api_test', ROOT / 'backend/migrations/versions/0003_taxon_media.py')
            migration = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(migration)
            migration.op = Operations(MigrationContext.configure(self.connection))
            migration.upgrade()
            self.bind = self.connection
        else:
            engine = create_engine('sqlite:///' + str(root / 'test.sqlite'))
            self.addCleanup(engine.dispose)
            @event.listens_for(engine, 'connect')
            def foreign_keys(connection, _):
                connection.execute('PRAGMA foreign_keys=ON')
            search.install(engine)  # `fold`, utilisée par les colonnes générées `recherche`.
            Base.metadata.create_all(engine)  # Uniquement base jetable de test.
            self.bind = engine
        self.app = create_app(self.config_path, engine=self.bind)
        self.app.config['TESTING'] = True
        if self.connection is not None:
            self.app.extensions['db_sessions'] = sessionmaker(self.connection, join_transaction_mode='create_savepoint', expire_on_commit=False)
        self.client = self.app.test_client()
        with self.db() as db:
            for key, family in enumerate(['ref.duree', 'ref.modalites', 'ref.approches', 'ref.type_seq', 'ref.thematiques', 'ref.type_mat', 'ref.type_outil', 'ref.difficulte'], 1):
                db.add(Thesaurus(id=100 + key, label='Catégorie ' + family, reference='', code=family))
                db.add(Thesaurus(id=key, label=family, reference=family, code='briseglace' if key == 7 else ''))
            if self.connection is not None:
                db.execute(text('ALTER SEQUENCE thesaurus_id_seq RESTART WITH 200'))
            db.commit()
        self.login('alice')

    def db(self):
        return self.app.extensions['db_sessions']()

    def login(self, name):
        self.token = self.client.get('/api/auth/session').json['csrf_token']
        response = self.mutate('post', '/api/auth/login', {'login': name, 'password': 'test-password'})
        self.assertEqual(response.status_code, 200, response.json)
        self.token = response.json['csrf_token']

    def mutate(self, method, path, json_data=None, **kwargs):
        if json_data is not None:
            kwargs['json'] = json_data
        return getattr(self.client, method)(path, headers={'X-CSRF-Token': self.token}, **kwargs)

    def animation_data(self):
        return {'titre': 'Une animation', 'statut': 3, 'fk_duree_id': 1, 'tags': [5, 5],
                'sequences': [{'titre': 'Introduction', 'description': 'Texte <&>', 'duree_minutes': 10,
                               'fk_modalite_id': 2, 'fk_approche_id': 3, 'fk_type_seq_id': 4, 'materiel': []}]}

    def create_animation(self):
        response = self.mutate('post', '/api/animations', self.animation_data())
        self.assertEqual(response.status_code, 201, response.json)
        return response.json

    def material_data(self):
        return {'nom': 'Un média', 'fk_type_mat_id': 6, 'thematiques': [5, 5]}

    def account_id(self, name):
        with self.db() as db:
            return db.scalar(select(Utilisateur.id).where(Utilisateur.nom == name))

    def external_account(self, email='ext@exemple.org', role='animateur', nom='Eva Externe', password='mot-de-passe-solide'):
        """Crée un compte depuis l'administration et définit son mot de passe via le lien envoyé."""
        self.login('admin')
        with patch('animmalle.notifications.send', return_value='sent') as send:
            response = self.mutate('post', '/api/accounts', {'nom': nom, 'email': email, 'role': role})
        self.assertEqual(response.status_code, 201, response.json)
        token = send.call_args.args[2].split('/mot-de-passe#')[1].split()[0]
        if password:
            self.assertEqual(self.mutate('post', '/api/auth/password/reset', {'token': token, 'password': password}).status_code, 204)
        return response.json, token

    def test_directory_users_start_as_animators_and_roles_apply_immediately(self):
        session_data = self.client.get('/api/auth/session').json
        self.assertEqual((session_data['role'], session_data['is_admin']), ('animateur', False))
        self.assertEqual(self.client.get('/api/accounts').status_code, 403)
        self.assertEqual(self.mutate('put', f'/api/accounts/{self.account_id("alice")}/role', {'role': 'administrateur'}).status_code, 403)
        self.login('admin')
        items = {item['nom']: item for item in self.client.get('/api/accounts').json['items']}
        self.assertEqual((items['alice']['organisme'], items['alice']['role'], items['alice']['externe']), ('PNC', 'animateur', False))
        self.assertTrue(items['admin']['role_impose'])
        alice, admin = items['alice']['id'], items['admin']['id']
        self.assertEqual(self.mutate('put', f'/api/accounts/{admin}/role', {'role': 'visiteur'}).status_code, 409)
        self.assertEqual(self.mutate('delete', f'/api/accounts/{alice}').status_code, 409)
        self.assertEqual(self.mutate('put', f'/api/accounts/{alice}', {'nom': 'x', 'email': 'x@y.fr', 'role': 'visiteur'}).status_code, 409)
        self.assertEqual(self.mutate('post', f'/api/accounts/{alice}/password-reset').status_code, 409)
        other = self.client.application.test_client()
        token = other.get('/api/auth/session').json['csrf_token']
        token = other.post('/api/auth/login', json={'login': 'alice', 'password': 'test-password'},
                           headers={'X-CSRF-Token': token}).json['csrf_token']
        self.assertEqual(self.mutate('put', f'/api/accounts/{alice}/role', {'role': 'administrateur'}).status_code, 200)
        promoted = other.get('/api/auth/session').json
        self.assertEqual((promoted['is_admin'], promoted['can_edit_thesaurus']), (True, True))
        self.assertEqual(other.get('/api/accounts').status_code, 200)
        self.mutate('put', f'/api/accounts/{alice}/role', {'role': 'visiteur'})
        self.assertEqual(other.post('/api/animations', json=self.animation_data(), headers={'X-CSRF-Token': token}).status_code, 403)
        # Les droits sont conservés d'une connexion à l'autre.
        self.login('alice')
        self.assertEqual(self.client.get('/api/auth/session').json['role'], 'visiteur')

    def test_visitor_can_only_read_and_download(self):
        key = self.create_animation()['id']
        self.login('admin')
        self.mutate('post', f'/api/animations/{key}/validate')
        self.external_account(role='visiteur')
        self.login_with('ext@exemple.org', 'mot-de-passe-solide')
        self.assertEqual(self.client.get('/api/animations').json['total'], 1)
        self.assertEqual(self.client.get(f'/api/animations/{key}/download').status_code, 200)
        for method, path in (('post', '/api/animations'), ('post', f'/api/animations/{key}/comments'),
                             ('post', '/api/outils'), ('post', '/api/media'), ('post', '/api/taxhub/import'),
                             ('put', f'/api/animations/{key}'), ('delete', f'/api/animations/{key}')):
            self.assertEqual(self.mutate(method, path, {}).status_code, 403, path)
        self.assertEqual(self.mutate('post', '/api/auth/logout').status_code, 204)

    def test_animator_edits_only_own_media_and_tools(self):
        media = self.mutate('post', '/api/media', {'nom': 'Photo', 'fk_type_mat_id': 6})
        self.assertEqual(media.status_code, 201, media.json)
        outil = self.mutate('post', '/api/outils', {'nom': 'Jeu', 'fk_type_outil_id': 7})
        self.assertEqual(outil.status_code, 201, outil.json)
        self.assertTrue(media.json['can_edit'] and outil.json['can_edit'])
        for kind, item, body in (('media', media.json, {'nom': 'Photo 2', 'fk_type_mat_id': 6}),
                                 ('outils', outil.json, {'nom': 'Jeu 2', 'fk_type_outil_id': 7})):
            path = f'/api/{kind}/{item["id"]}'
            self.login('bob')
            self.assertFalse(self.client.get(path).json['can_edit'])
            self.assertEqual(self.mutate('put', path, body).status_code, 403)
            self.login('alice')
            self.assertEqual(self.mutate('put', path, body).status_code, 200)
            self.assertEqual(self.mutate('delete', path).status_code, 403)
            self.login('admin')
            self.assertEqual(self.mutate('delete', path).status_code, 204)

    def login_with(self, login, password, expected=200):
        self.token = self.client.get('/api/auth/session').json['csrf_token']
        response = self.mutate('post', '/api/auth/login', {'login': login, 'password': password})
        self.assertEqual(response.status_code, expected, response.json)
        if expected == 200:
            self.token = response.json['csrf_token']
        return response

    def test_external_account_creation_and_password_links(self):
        self.settings['auth']['users'][1]['email'] = 'Alice@pnc.fr'
        self.app.extensions['settings']['auth']['users'][1]['email'] = 'Alice@pnc.fr'
        self.login('admin')
        check = self.client.get('/api/accounts/check-email?email=alice@PNC.fr').json
        self.assertFalse(check['available'])
        self.assertIn('LDAP', check['message'])
        data = {'nom': 'Autre', 'email': 'alice@pnc.fr', 'role': 'animateur'}
        self.assertIn('email', self.mutate('post', '/api/accounts', data).json['error']['fields'])
        self.assertIn('nom', self.mutate('post', '/api/accounts', {**data, 'nom': 'Alice', 'email': 'a@b.fr'}).json['error']['fields'])
        self.assertFalse(self.client.get('/api/accounts/check-email?email=faux').json['available'])
        self.assertEqual(self.mutate('post', '/api/accounts', {**data, 'mot_de_passe': 'x'}).status_code, 422)
        account, token = self.external_account(email='Ext@Exemple.org', password=None)
        self.assertEqual((account['organisme'], account['email'], account['mail'], account['actif']),
                         ('Extérieur', 'ext@exemple.org', 'sent', False))
        self.assertNotIn('mot_de_passe', account)
        self.assertFalse(self.client.get('/api/accounts/check-email?email=ext@exemple.org').json['available'])
        self.assertTrue(self.client.get(f'/api/accounts/check-email?email=ext@exemple.org&id={account["id"]}').json['available'])
        self.assertEqual(self.mutate('post', '/api/accounts', {**data, 'nom': 'Doublon', 'email': 'EXT@exemple.org'}).status_code, 422)
        self.assertEqual(self.mutate('post', '/api/auth/password/reset', {'token': token, 'password': 'court'}).status_code, 422)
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
            self.assertEqual(self.mutate('post', f'/api/accounts/{account["id"]}/password-reset').json, {'mail': 'sent'})
        self.assertEqual(send.call_args.args[0], ['eva@exemple.org'])
        token = send.call_args.args[2].split('/mot-de-passe#')[1].split()[0]
        self.assertEqual(external.get('/api/animations').status_code, 200)
        self.assertEqual(self.mutate('post', '/api/auth/password/reset',
                                     {'token': token, 'password': 'un-autre-mot-de-passe'}).status_code, 204)
        self.assertEqual(external.get('/api/animations').status_code, 401)
        self.assertEqual(self.mutate('delete', f'/api/accounts/{account["id"]}').status_code, 204)
        self.login_with('eva@exemple.org', 'un-autre-mot-de-passe', 401)

    def test_forgot_password_and_expired_link(self):
        account, token = self.external_account(password=None)
        with self.db() as db:
            item = db.get(Utilisateur, account['id'])
            item.jeton_expiration = item.jeton_envoi = datetime(2000, 1, 1)
            db.commit()
        self.assertEqual(self.mutate('post', '/api/auth/password/reset',
                                     {'token': token, 'password': 'mot-de-passe-solide'}).status_code, 400)
        self.mutate('post', '/api/auth/logout')
        self.token = self.client.get('/api/auth/session').json['csrf_token']
        with patch('animmalle.notifications.Thread') as thread:
            known = self.mutate('post', '/api/auth/password/forgot', {'email': 'EXT@exemple.org'})
            again = self.mutate('post', '/api/auth/password/forgot', {'email': 'ext@exemple.org'})
            unknown = self.mutate('post', '/api/auth/password/forgot', {'email': 'inconnu@exemple.org'})
            directory = self.mutate('post', '/api/auth/password/forgot', {'email': 'alice'})
        self.assertEqual({(r.status_code, r.json['mail_enabled']) for r in (known, again, unknown, directory)}, {(200, False)})
        thread.assert_called_once()

    def test_external_login_in_only_oidc_mode_and_directory_takeover(self):
        self.external_account(role='visiteur')
        self.enable_oidc(only=True)
        self.login_with('ext@exemple.org', 'mot-de-passe-solide')
        from unittest import mock
        with mock.patch('animmalle.oidc.exchange_code', return_value={'preferred_username': 'bob'}), \
                mock.patch('animmalle.api.auth.lookup_user', return_value={'name': 'Eva Externe', 'groups': [], 'email': 'ext@exemple.org'}):
            self.token = self.client.get('/api/auth/session').json['csrf_token']
            response = self.mutate('post', '/api/auth/oidc/callback', {'code': 'c', 'code_verifier': 'v' * 43})
        # Même adresse : le compte extérieur devient un compte de l'annuaire, animateur, sans mot de passe local.
        self.assertEqual(response.json['role'], 'animateur')
        with self.db() as db:
            item = db.scalar(select(Utilisateur).where(Utilisateur.email == 'ext@exemple.org'))
            self.assertEqual((item.origine, item.identifiant, item.mot_de_passe), ('annuaire', 'bob', None))

    def test_ldap_email_lookup_for_external_accounts(self):
        from animmalle.auth import directory_has
        from werkzeug.exceptions import ServiceUnavailable
        config = yaml.safe_load((ROOT / 'installation/config_principal.example.yaml').read_text())['auth']
        with self.app.app_context(), patch('ldap3.Connection') as factory, patch('ldap3.Server'), patch('ldap3.Tls'):
            self.app.extensions['settings']['auth'] = config
            with self.assertRaises(ServiceUnavailable):
                directory_has('email', 'a@b.fr')
            config['ldap'].update(service_bind_dn='reader', service_password='test')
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
        self.assertEqual(self.client.post('/api/animations', json=self.animation_data()).status_code, 403)
        response = self.client.get('/api/animations', headers={'Origin': 'http://front.test'})
        self.assertEqual(response.headers['Access-Control-Allow-Origin'], 'http://front.test')
        self.assertEqual(response.headers['Access-Control-Expose-Headers'], 'Content-Disposition')
        self.assertEqual(self.client.get('/api/animations', headers={'Origin': 'http://evil.test'}).status_code, 403)
        response = self.mutate('post', '/api/auth/logout')
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.client.get('/api/animations').status_code, 401)
        self.assertEqual(self.client.get('/api/auth/session').status_code, 200)

    def enable_oidc(self, only=False):
        self.settings['auth']['oidc'] = {'provider_name': 'Échange', 'discovery_url': 'http://idp.test/.well-known',
                                         'client_id': 'cid', 'client_secret': 'secret', 'only_oidc_connexion': only}
        self.config_path.write_text(yaml.safe_dump(self.settings))
        self.client = create_app(self.config_path, engine=self.app.extensions['db_engine']).test_client()
        self.client.application.config['TESTING'] = True
        self.client.application.extensions['db_sessions'] = self.app.extensions['db_sessions']
        self.token = self.client.get('/api/auth/session').json['csrf_token']

    def test_oidc_disabled_by_default(self):
        self.assertEqual(self.client.get('/api/auth/oidc/config').json,
                         {'enabled': False, 'provider': 'OpenID', 'only': False})
        self.assertEqual(self.client.get('/api/auth/oidc/authorize?state=abcdefgh&code_challenge=' + 'a' * 43).status_code, 400)

    def test_oidc_login_flow_and_only_mode(self):
        from unittest import mock
        self.enable_oidc(only=True)
        self.assertEqual(self.client.get('/api/auth/oidc/config').json, {'enabled': True, 'provider': 'Échange', 'only': True})
        # le formulaire est refusé, même avec de bons identifiants
        self.assertEqual(self.mutate('post', '/api/auth/login', {'login': 'alice', 'password': 'test-password'}).status_code, 403)
        discovery = {'authorization_endpoint': 'http://idp.test/authorize'}
        with mock.patch('animmalle.oidc.discovery', return_value=discovery):
            url = self.client.get('/api/auth/oidc/authorize?state=abcdefgh&code_challenge=' + 'a' * 43).json['url']
            self.assertIn('code_challenge_method=S256', url)
            self.assertIn('redirect_uri=http%3A%2F%2Ffront.test%2Foidc', url)
            self.assertNotIn('prompt=none', url)
            silent = self.client.get('/api/auth/oidc/authorize?silent=1&state=abcdefgh&code_challenge=' + 'a' * 43).json['url']
            self.assertIn('prompt=none', silent)
            self.assertEqual(self.client.get('/api/auth/oidc/authorize?state=abcdefgh&code_challenge=court').status_code, 400)
        body = {'code': 'c', 'code_verifier': 'v' * 43}
        self.assertEqual(self.mutate('post', '/api/auth/oidc/callback', {'code': 'c'}).status_code, 400)
        with mock.patch('animmalle.oidc.exchange_code', return_value={'preferred_username': 'inconnu'}):
            self.assertEqual(self.mutate('post', '/api/auth/oidc/callback', body).status_code, 403)
        with mock.patch('animmalle.oidc.exchange_code', return_value={'preferred_username': 'admin', 'email': 'alice@x'}):
            response = self.mutate('post', '/api/auth/oidc/callback', body)
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(response.json['user']['name'], 'admin')
        self.assertTrue(response.json['is_admin'])
        self.assertEqual(self.client.get('/api/animations').status_code, 200)

    def test_oidc_with_password_form_still_allowed(self):
        self.enable_oidc(only=False)
        self.assertFalse(self.client.get('/api/auth/oidc/config').json['only'])
        self.login('alice')

    def test_login_invalid_and_session_rotation(self):
        previous = self.token
        self.assertEqual(self.mutate('post', '/api/auth/login', {'login': 'alice', 'password': 'bad'}).status_code, 401)
        self.login('bob')
        self.assertNotEqual(previous, self.token)
        self.assertEqual(self.client.post('/api/auth/logout', headers={'X-CSRF-Token': previous}).status_code, 403)

    def test_animation_lifecycle_permissions_and_comments(self):
        item = self.create_animation()
        key = item['id']
        self.assertEqual(set(item['tags']), {1, 5})
        comment = self.mutate('post', f'/api/animations/{key}/comments', {'commentaire': 'Bonjour'})
        self.assertEqual(comment.status_code, 201)
        self.login('bob')
        self.assertEqual(self.client.get(f'/api/animations/{key}').status_code, 403)
        self.assertEqual(self.client.get('/api/animations').json['total'], 0)
        self.assertEqual(self.mutate('put', f'/api/animations/{key}', self.animation_data()).status_code, 403)
        self.login('admin')
        self.assertEqual(self.mutate('post', f'/api/animations/{key}/validate').status_code, 200)
        self.login('bob')
        self.assertEqual(self.client.get(f'/api/animations/{key}').status_code, 200)
        self.assertEqual(self.mutate('delete', f"/api/animations/{key}/comments/{comment.json['id']}").status_code, 403)
        self.login('alice')
        self.assertEqual(self.mutate('delete', f"/api/animations/{key}/comments/{comment.json['id']}").status_code, 204)
        self.assertEqual(self.mutate('delete', f'/api/animations/{key}').status_code, 403)
        self.login('admin')
        self.assertEqual(self.mutate('delete', f'/api/animations/{key}').status_code, 204)
        with self.db() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Sequence)), 0)

    def test_sequences_update_reorder_remove_and_rollback(self):
        item = self.create_animation()
        key = item['id']
        data = self.animation_data()
        data['sequences'][0]['id'] = item['sequences'][0]['id']
        data['sequences'].append({**data['sequences'][0], 'titre': 'Deuxième'})
        data['sequences'][1].pop('id')
        response = self.mutate('put', f'/api/animations/{key}', data)
        self.assertEqual(response.status_code, 200, response.json)
        data['sequences'] = response.json['sequences'][::-1]
        response = self.mutate('put', f'/api/animations/{key}', data)
        self.assertEqual([s['titre'] for s in response.json['sequences']], ['Deuxième', 'Introduction'])
        bad = copy.deepcopy(data)
        bad['titre'] = 'Ne doit pas être enregistré'
        bad['sequences'][1]['duree_minutes'] = 0
        self.assertEqual(self.mutate('put', f'/api/animations/{key}', bad).status_code, 422)
        self.assertEqual(self.client.get(f'/api/animations/{key}').json['titre'], data['titre'])
        data['sequences'] = []
        self.assertEqual(self.mutate('put', f'/api/animations/{key}', data).status_code, 200)
        with self.db() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Sequence)), 0)

    def test_sequences_list_filters_visibility_and_copy(self):
        item = self.create_animation()
        with self.db() as db:
            db.add(Thesaurus(id=300, label='Développement', reference='ref.type_seq', code=''))
            db.commit()
        data = self.animation_data()
        data['sequences'][0].update(titre='Jeu du castor', fk_type_seq_id=300)
        other = self.mutate('post', '/api/animations', data).json
        result = self.client.get('/api/sequences').json
        self.assertEqual(result['total'], 2)
        self.assertEqual(result['items'][0]['titre'], 'Introduction')
        self.assertEqual(result['items'][0]['animation']['id'], item['id'])
        self.assertEqual(self.client.get('/api/sequences?q=jeu&q=castor').json['total'], 1)
        self.assertEqual(self.client.get('/api/sequences?q=jeu&q=absent').json['total'], 0)
        self.assertEqual(self.client.get('/api/sequences?type=300').json['total'], 1)
        self.assertEqual(self.client.get('/api/sequences?type=300&approche=99').json['total'], 0)
        self.assertEqual(self.client.get('/api/sequences?type=x').status_code, 422)
        # Copie : une séquence sans identifiant crée une séquence distincte, l'originale reste intacte.
        copy_data = self.animation_data()
        copy_data['sequences'] = [{key: value for key, value in result['items'][1].items() if key not in ('id', 'animation')}]
        copy_data['sequences'][0]['titre'] = 'Copie modifiée'
        created = self.mutate('post', '/api/animations', copy_data)
        self.assertEqual(created.status_code, 201, created.json)
        self.assertNotIn(created.json['sequences'][0]['id'], [s['id'] for s in result['items']])
        self.assertEqual(self.client.get(f"/api/animations/{other['id']}").json['sequences'][0]['titre'], 'Jeu du castor')
        self.assertEqual(self.client.get('/api/sequences').json['total'], 3)
        # Une copie non modifiée n'apparaît pas une seconde fois dans la liste.
        same = self.animation_data()
        same['sequences'] = [{key: value for key, value in result['items'][1].items() if key not in ('id', 'animation')}]
        self.assertEqual(self.mutate('post', '/api/animations', same).status_code, 201)
        self.assertEqual(self.client.get('/api/sequences').json['total'], 3)
        # Les séquences d'animations privées restent invisibles aux autres utilisateurs.
        self.login('bob')
        self.assertEqual(self.client.get('/api/sequences').json['total'], 0)

    def test_foreign_sequence_and_validation_refused(self):
        first, second = self.create_animation(), self.create_animation()
        data = self.animation_data()
        data['sequences'][0]['id'] = first['sequences'][0]['id']
        self.assertEqual(self.mutate('put', f"/api/animations/{second['id']}", data).status_code, 422)
        data = self.animation_data()
        data['statut'] = 1
        self.assertEqual(self.mutate('post', '/api/animations', data).status_code, 403)
        data['statut'] = 4
        self.assertEqual(self.mutate('post', '/api/animations', data).status_code, 403)
        data['statut'] = 5
        self.assertEqual(self.mutate('post', '/api/animations', data).status_code, 422)
        data['statut'] = True
        self.assertEqual(self.mutate('post', '/api/animations', data).status_code, 422)
        data = self.animation_data()
        data['auteurs'] = 'admin'
        self.assertEqual(self.mutate('post', '/api/animations', data).status_code, 422)

    def test_material_file_search_delete_and_export(self):
        response = self.mutate('post', '/api/media', content_type='multipart/form-data',
                               data={'data': json.dumps(self.material_data()), 'file': (io.BytesIO(b'%PDF test'), '../../test.pdf')})
        self.assertEqual(response.status_code, 201, response.json)
        key = response.json['id']
        self.assertNotIn('url', response.json)
        response = self.client.get(f'/api/media/{key}/file')
        self.assertEqual(response.data, b'%PDF test')
        response.close()
        self.assertEqual(self.client.get('/api/media?tag=5').json['total'], 1)
        nom = self.material_data()['nom']
        self.assertEqual(self.client.get(f'/api/media?q={nom[:3].upper()}').json['total'], 1)
        self.assertEqual(self.client.get('/api/media?q=%25zzz_').json['total'], 0)
        neighbors = self.client.get(f'/api/media/{key}/neighbors').json
        self.assertEqual((neighbors['found'], neighbors['previous'], neighbors['next'], neighbors['total']), (True, None, None, 1))
        self.assertFalse(self.client.get(f'/api/media/{key}/neighbors?q=%25zzz_').json['found'])
        self.assertEqual(self.mutate('delete', f'/api/media/{key}').status_code, 403)
        response = self.client.get(f'/api/media/{key}/download')
        with ZipFile(io.BytesIO(response.data)) as archive:
            self.assertTrue(any(name.endswith('.odt') for name in archive.namelist()))
            self.assertTrue(any(name.startswith('medias/') for name in archive.namelist()))
        self.login('admin')
        self.assertEqual(self.mutate('delete', f'/api/media/{key}').status_code, 204)
        self.assertTrue(list(Path(self.settings['paths']['uploads']).glob('*.pdf')))

    def test_upload_too_large_has_french_message(self):
        self.login('admin')
        self.app.config['MAX_CONTENT_LENGTH'] = 1024 * 1024
        response = self.mutate('post', '/api/media', data={'data': '{}', 'file': (io.BytesIO(b'x' * 2 * 1024 * 1024), 'a.mp4')},
                               content_type='multipart/form-data')
        self.assertEqual(response.status_code, 413)
        self.assertIn('limite : 1 Mo', response.json['error']['message'])

    def test_files_config_lists_allowed_extensions(self):
        response = self.client.get('/api/files/config')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['allowed_extensions'], sorted(self.settings['backend']['allowed_extensions']))

    def test_outil_facilitateur_crud_and_separation(self):
        data = {'nom': 'Un outil', 'fk_type_outil_id': 7, 'difficulte_id': 8, 'variante': '<p>v</p>', 'materiel': '<p>m</p>'}
        response = self.mutate('post', '/api/outils', data)
        self.assertEqual(response.status_code, 201, response.json)
        key = response.json['id']
        self.assertEqual(response.json['difficulte_id'], 8)
        self.assertNotIn('localisation', response.json)
        # Un type de média n'est pas un type d'outil, et inversement.
        self.assertEqual(self.mutate('post', '/api/outils', {**data, 'fk_type_outil_id': 6}).status_code, 422)
        self.assertEqual(self.mutate('post', '/api/media', {'nom': 'x', 'fk_type_mat_id': 7}).status_code, 422)
        self.assertEqual(self.client.get('/api/outils?q=outil').json['total'], 1)
        self.assertEqual(self.client.get('/api/outils?difficulte=8').json['total'], 1)
        self.assertEqual(self.client.get('/api/outils?difficulte=1').json['total'], 0)
        self.assertEqual(self.client.get('/api/media?q=outil').json['total'], 0)
        self.assertEqual(self.client.get(f'/api/outils/{key}').json['nom'], 'Un outil')
        self.assertEqual(self.client.get(f'/api/media/{key}').status_code, 404)
        response = self.client.get(f'/api/outils/{key}/download')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.mutate('delete', f'/api/outils/{key}').status_code, 403)
        self.login('admin')
        self.mutate('put', '/api/pages/briseglace', {'contenu': 'Page'})
        self.assertEqual(self.client.get('/api/pages/briseglace').json['documents'][0]['id'], key)
        self.assertEqual(self.mutate('put', f'/api/outils/{key}', {**data, 'nom': 'Renommé'}).json['nom'], 'Renommé')
        self.assertEqual(self.mutate('delete', f'/api/outils/{key}').status_code, 204)
        self.assertEqual(self.client.get(f'/api/outils/{key}').status_code, 404)

    def test_taxhub_search_media_and_import(self):
        from animmalle import taxhub
        medias = [{'id_media': 5, 'titre': 'Salamandre', 'auteur': 'A', 'source': 'PNC', 'id_type': 2,
                   'media_url': 'https://taxhub.test/static/medias/92 Salamandre.jpg'}]
        taxa = [{'cd_ref': 92, 'lb_nom': 'Salamandra salamandra', 'nom_vern': 'Salamandre', 'search_name': 'x'},
                {'cd_ref': 93, 'lb_nom': 'Sans media', 'nom_vern': None}]
        taxhub._NO_MEDIA.clear()
        taxhub._ILLUSTRATED.update(refs=None, at=0.0)
        def fake(url, limit):
            if 'allnamebylist' in url:
                return json.dumps(taxa).encode()
            if url.endswith('/tmedias/'):
                # Liste globale indisponible : repli sur la vérification taxon par taxon.
                raise URLError('indisponible')
            if 'bycdref/93' in url:
                return b'[]'
            if 'bycdref/92' in url:
                return json.dumps(medias).encode()
            self.assertEqual(url, 'https://taxhub.test/static/medias/92%20Salamandre.jpg')
            return b'\xff\xd8 image'
        with patch.object(taxhub, '_get', fake):
            self.assertEqual([item['cd_ref'] for item in self.client.get('/api/taxhub/taxa?q=sala').json['items']], [92])
            self.assertEqual(self.client.get('/api/taxhub/taxa?q=sa').json['items'], [])
            with self.db() as db:
                self.assertEqual(list(db.scalars(select(TaxonMedia.cd_ref))), [92])
            # Un taxon déjà enregistré n'est plus revérifié, même si TaxHub ne publie plus son média.
            medias.clear()
            taxhub._NO_MEDIA.clear()
            self.assertEqual([item['cd_ref'] for item in self.client.get('/api/taxhub/taxa?q=sala').json['items']], [92])
            medias.append({'id_media': 5, 'titre': 'Salamandre', 'auteur': 'A', 'source': 'PNC', 'id_type': 2,
                           'media_url': 'https://taxhub.test/static/medias/92 Salamandre.jpg'})
            self.assertEqual(self.client.get('/api/taxhub/taxa/92/media').json['items'][0]['id_media'], 5)
            self.assertEqual(self.mutate('post', '/api/taxhub/import', {'cd_ref': 92, 'id_media': 6, 'fk_type_mat_id': 6}).status_code, 404)
            self.assertEqual(self.mutate('post', '/api/taxhub/import', {'cd_ref': 92, 'id_media': 5}).status_code, 422)
            response = self.mutate('post', '/api/taxhub/import', {'cd_ref': 92, 'id_media': 5, 'fk_type_mat_id': 6})
            self.assertEqual(response.status_code, 201, response.json)
            self.assertEqual(response.json['nom'], 'Salamandre')
            self.assertEqual(response.json['extension'], 'jpg')

    def test_taxhub_search_uses_media_list(self):
        from animmalle import taxhub
        # Le taxon illustré arrive après de nombreux taxons trouvés par leur auteur (« Blainville ») : il doit
        # rester proposé, sans interroger TaxHub taxon par taxon.
        taxa = [{'cd_ref': 1000 + index, 'lb_nom': f'Genre{index}', 'nom_vern': None,
                 'nom_valide': f'Genre{index} Blainville, 1816'} for index in range(300)]
        taxa += [{'cd_ref': 60636, 'lb_nom': 'Meles meles', 'nom_vern': 'Blaireau européen, Blaireau'},
                 {'cd_ref': 60637, 'lb_nom': 'Blaireautus', 'nom_vern': None},
                 {'cd_ref': 1001, 'lb_nom': 'Blainvillea', 'nom_vern': None}]
        calls = []
        taxhub._ILLUSTRATED.update(refs=None, at=0.0)
        def fake(url, limit):
            calls.append(url)
            if 'allnamebylist' in url:
                self.assertIn(f'limit={taxhub.MAX_CANDIDATES}', url)
                return json.dumps(taxa).encode()
            if url.endswith('/tmedias/'):
                return json.dumps([{'cd_ref': 60636, 'id_media': 1}, {'cd_ref': 1001, 'id_media': 2}]).encode()
            self.fail(url)
        with patch.object(taxhub, '_get', fake):
            items = self.client.get('/api/taxhub/taxa?q=blai').json['items']
            self.assertEqual([item['cd_ref'] for item in items], [60636, 1001])
            # Liste des médias gardée en cache entre deux recherches.
            self.client.get('/api/taxhub/taxa?q=blair')
        self.assertEqual(sum(url.endswith('/tmedias/') for url in calls), 1)
        taxhub._ILLUSTRATED.update(refs=None, at=0.0)

    def test_taxhub_sort_by_vernacular_name(self):
        from animmalle import taxhub
        items = [{'lb_nom': 'Zus', 'nom_vern': None}, {'lb_nom': 'Vulpina sp', 'nom_vern': None},
                 {'lb_nom': 'A', 'nom_vern': 'Laîche des renards'}, {'lb_nom': 'B', 'nom_vern': 'Renard roux, Goupil'},
                 {'lb_nom': 'C', 'nom_vern': "Vulpie queue-d'écureuil"}, {'lb_nom': 'D', 'nom_vern': 'Vigne des Vulpins'},
                 {'lb_nom': 'E', 'nom_vern': 'Vulpie queue-de-rat'}]
        ranked = sorted(items, key=lambda item: taxhub._sort_key(item, 'vulp'))
        self.assertEqual([item['lb_nom'] for item in ranked], ['C', 'E', 'D', 'A', 'B', 'Vulpina sp', 'Zus'])

    def test_material_thumbnail(self):
        from PIL import Image
        picture = io.BytesIO()
        Image.new('RGBA', (2000, 1000), (255, 0, 0, 128)).save(picture, 'PNG')
        result = self.mutate('post', '/api/media', content_type='multipart/form-data',
                             data={'data': json.dumps(self.material_data()),
                                   'file': (io.BytesIO(picture.getvalue()), 'grande.png')})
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
        self.mutate('post', f'/api/media/{key}/file', data={'file': (io.BytesIO(b'zip'), 'archive.zip')})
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
        self.mutate('post', f'/api/media/{key}/file', data={'file': (io.BytesIO(b'%PDF casse'), 'casse.pdf')})
        with patch('shutil.which', return_value=None):
            self.assertEqual(self.client.get(f'/api/media/{key}/thumbnail').status_code, 503)
        self.mutate('post', f'/api/media/{key}/file', data={'file': (io.BytesIO(b'x'), 'film.mp4')})
        with patch('shutil.which', return_value=None):
            self.assertEqual(self.client.get(f'/api/media/{key}/thumbnail').status_code, 503)
        with patch('shutil.which', return_value='/usr/bin/ffmpeg'):
            with patch('subprocess.run', side_effect=subprocess.CalledProcessError(1, 'ffmpeg')):
                self.assertEqual(self.client.get(f'/api/media/{key}/thumbnail').status_code, 422)

    def test_presentation_thumbnail(self):
        from PIL import Image
        result = self.mutate('post', '/api/media', content_type='multipart/form-data',
                             data={'data': json.dumps(self.material_data()),
                                   'file': (io.BytesIO(b'pptx'), 'cours.pptx')})
        key = result.json['id']
        self.assertEqual(self.client.get(f'/api/media/{key}').json['extension'], 'pptx')
        calls = []

        def fake_run(command, **kwargs):
            calls.append(command[0])
            if command[0].endswith(('libreoffice', 'soffice')):
                Image.new('RGB', (10, 10)).save(Path(command[command.index('--outdir') + 1]) / (Path(command[-1]).stem + '.pdf'))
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
        result = self.mutate('post', '/api/media', content_type='multipart/form-data',
                             data={'data': json.dumps(self.material_data()),
                                   'file': (io.BytesIO(b'wma'), 'son.wma')})
        key = result.json['id']
        with patch('shutil.which', return_value='/usr/bin/ffmpeg'):
            with patch('subprocess.Popen') as popen:
                def convert(command, **kwargs):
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
        result = self.mutate('post', '/api/media', content_type='multipart/form-data',
                             data={'data': json.dumps(self.material_data()),
                                   'file': (io.BytesIO(b'avi'), 'film.avi')})
        key = result.json['id']
        with patch('shutil.which', return_value=None):
            self.assertEqual(self.client.get(f'/api/media/{key}/preview').status_code, 503)
        with patch('shutil.which', return_value='/usr/bin/ffmpeg'):
            with patch('subprocess.Popen') as popen:
                def convert(command, **kwargs):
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
        self.mutate('post', f'/api/media/{key}/file', data={'file': (io.BytesIO(b'avi2'), 'autre.avi')})
        with patch('shutil.which', return_value='/usr/bin/ffmpeg'):
            with patch('subprocess.Popen') as popen:
                popen.return_value = MagicMock(wait=MagicMock(side_effect=subprocess.TimeoutExpired('ffmpeg', 40)))
                self.assertEqual(self.client.get(f'/api/media/{key}/preview').status_code, 503)

    def test_material_preview(self):
        result = self.mutate('post', '/api/media', content_type='multipart/form-data',
                             data={'data': json.dumps(self.material_data()),
                                   'file': (io.BytesIO(b'%PDF test'), 'test.pdf')})
        key = result.json['id']
        response = self.client.get(f'/api/media/{key}/preview')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, 'application/pdf')
        self.assertEqual(response.data, b'%PDF test')
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        response.close()
        self.login('admin')
        self.mutate('post', f'/api/media/{key}/file',
                    data={'file': (io.BytesIO(b'office'), 'test.odt')})
        with patch('shutil.which', return_value=None):
            self.assertEqual(self.client.get(f'/api/media/{key}/preview').status_code, 503)
        with patch('shutil.which', return_value='/usr/bin/libreoffice'):
            with patch('subprocess.run') as convert:
                def produce(command, **kwargs):
                    output = Path(command[command.index('--outdir') + 1])
                    (output / (Path(command[-1]).stem + '.pdf')).write_bytes(b'%PDF converted')
                convert.side_effect = produce
                response = self.client.get(f'/api/media/{key}/preview')
                self.assertEqual(response.data, b'%PDF converted')
                response.close()
            with patch('subprocess.run'):
                self.assertEqual(self.client.get(f'/api/media/{key}/preview').status_code, 422)
        self.assertEqual(self.client.get('/api/media/999999/preview').status_code, 404)

    def test_material_relations_and_invalid_upload(self):
        result = self.mutate('post', '/api/media', self.material_data())
        key = result.json['id']
        data = self.animation_data()
        data['sequences'][0]['materiel'] = [key]
        anim = self.mutate('post', '/api/animations', data).json
        self.login('admin')
        response = self.mutate('post', f'/api/media/{key}/file',
                               data={'file': (io.BytesIO(b'bad'), 'test.exe')})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.mutate('delete', f'/api/media/{key}').status_code, 204)
        self.assertEqual(self.client.get(f"/api/animations/{anim['id']}").json['sequences'][0]['materiel'], [])

    def test_file_routes_headers_and_tracking(self):
        """Mêmes en-têtes et mêmes événements de suivi pour les fichiers des médias et des outils."""
        from PIL import Image
        from sqlalchemy import select
        from animmalle.models import EvenementUsage
        picture = io.BytesIO()
        Image.new('RGB', (40, 20), 'red').save(picture, 'PNG')
        media = self.mutate('post', '/api/media', content_type='multipart/form-data',
                            data={'data': json.dumps(self.material_data()),
                                  'file': (io.BytesIO(picture.getvalue()), 'image.png')})
        tool = self.mutate('post', '/api/outils', content_type='multipart/form-data',
                           data={'data': json.dumps({'nom': 'Un outil', 'fk_type_outil_id': 7, 'difficulte_id': 8}),
                                 'file': (io.BytesIO(b'%PDF test'), 'outil.pdf')})
        self.assertEqual((media.status_code, tool.status_code), (201, 201), (media.json, tool.json))

        for base, key, preview_type in (('media', media.json['id'], 'image/png'), ('outils', tool.json['id'], 'application/pdf')):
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
            events = db.execute(select(EvenementUsage.ressource, EvenementUsage.ressource_id)
                                .where(EvenementUsage.type == 'telechargement')).all()
        self.assertEqual([tuple(row) for row in events], [('outil', str(tool.json['id']))] * 2)

    def test_banners_admin_crud_and_random(self):
        from PIL import Image
        root = Path(self.settings['paths']['banners'])
        buffer = io.BytesIO()
        Image.new('RGB', (40, 20), 'red').save(buffer, 'PNG')
        self.login('admin')
        self.assertEqual(self.client.get('/api/banners/random').status_code, 404)
        self.assertEqual(self.client.get('/api/banners').json, {'items': []})
        files_data = {'file': (io.BytesIO(buffer.getvalue()), 'Ma bannière.png')}
        bad = self.mutate('post', '/api/banners', data={'file': (io.BytesIO(b'pas une image'), 'x.png')},
                          content_type='multipart/form-data')
        self.assertEqual(bad.status_code, 422)
        created = self.mutate('post', '/api/banners', data=files_data, content_type='multipart/form-data')
        self.assertEqual(created.status_code, 201, created.json)
        name = created.json['name']
        self.assertEqual(self.mutate('put', f'/api/banners/{name}', {'position': 80}).json['position'], 80)
        self.assertEqual(self.mutate('put', f'/api/banners/{name}', {'position': 101}).status_code, 422)
        self.assertEqual(self.mutate('put', '/api/banners/../x.png', {'position': 5}).status_code, 404)
        self.assertEqual(self.client.get('/api/banners/random').json, {'name': name, 'position': 80})
        self.assertEqual(self.client.get(f'/api/banners/{name}/image').mimetype, 'image/png')
        self.assertEqual(self.client.get('/api/banners/%2e%2e%2fx/image').status_code, 404)
        self.login('bob')
        self.assertEqual(self.client.get('/api/banners').status_code, 403)
        self.assertEqual(self.mutate('delete', f'/api/banners/{name}').status_code, 403)
        self.login('admin')
        self.assertEqual(self.mutate('delete', f'/api/banners/{name}').status_code, 204)
        self.assertEqual(self.client.get('/api/banners').json, {'items': []})

    def test_thesaurus_reserved_to_thesaurus_groups(self):
        auth = self.client.application.extensions['settings']['auth']
        auth['admin_groups'] = ['admin', 'autre']
        auth['thesaurus_groups'] = ['admin']
        auth['users'][2]['groups'] = ['autre']
        self.login('bob')
        self.assertTrue(self.client.get('/api/auth/session').json['is_admin'])
        self.assertFalse(self.client.get('/api/auth/session').json['can_edit_thesaurus'])
        data = {'label': 'Tag', 'reference': 'ref.thematiques'}
        self.assertEqual(self.mutate('post', '/api/thesaurus', data).status_code, 403)
        self.assertEqual(self.mutate('put', '/api/thesaurus/5', {'label': 'Autre'}).status_code, 403)
        self.assertEqual(self.mutate('delete', '/api/thesaurus/5').status_code, 403)
        self.assertEqual(self.mutate('delete', '/api/thesaurus/5/pictogram').status_code, 403)
        self.login('admin')
        self.assertTrue(self.client.get('/api/auth/session').json['can_edit_thesaurus'])
        self.assertEqual(self.mutate('post', '/api/thesaurus', data).status_code, 201)

    def test_thesaurus_duplicates_references_and_delete(self):
        self.assertEqual(self.mutate('post', '/api/thesaurus', {'label': 'Tag', 'reference': 'ref.thematiques'}).status_code, 403)
        self.login('admin')
        data = {'label': 'Tag', 'reference': 'ref.thematiques'}
        created = self.mutate('post', '/api/thesaurus', data)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(self.mutate('post', '/api/thesaurus', data).status_code, 409)
        self.assertEqual(self.mutate('delete', '/api/thesaurus/105').status_code, 409)
        self.assertEqual(self.mutate('delete', f"/api/thesaurus/{created.json['id']}").status_code, 204)
        self.create_animation()
        self.assertEqual(self.mutate('delete', '/api/thesaurus/1').status_code, 409)

    def test_thesaurus_tool_type_code_generated(self):
        self.login('admin')

        def create(label, reference='ref.type_outil'):
            response = self.mutate('post', '/api/thesaurus', {'label': label, 'reference': reference})
            self.assertEqual(response.status_code, 201, response.json)
            return response.json['code']

        self.assertEqual(create('Débats & échanges'), 'debats_echanges')
        self.assertEqual(create('Debats, echanges'), 'debats_echanges_2')
        self.assertEqual(create('???'), 'type_outil')
        self.assertEqual(create('Forêt', 'ref.thematiques'), '')

    def test_thesaurus_move_changes_display_order(self):
        self.login('admin')
        first = self.mutate('post', '/api/thesaurus', {'label': 'B', 'reference': 'ref.thematiques'}).json
        second = self.mutate('post', '/api/thesaurus', {'label': 'A', 'reference': 'ref.thematiques'}).json
        self.assertEqual(second['position'], first['position'] + 1)

        def order():
            items = self.client.get('/api/thesaurus?reference=ref.thematiques').json['items']
            return [item['label'] for item in items if item['label'] in ('A', 'B')]

        self.assertEqual(order(), ['B', 'A'])
        self.assertEqual(self.mutate('put', f"/api/thesaurus/{second['id']}/move", {'direction': 'up'}).status_code, 200)
        self.assertEqual(order(), ['A', 'B'])
        self.assertEqual(self.mutate('put', f"/api/thesaurus/{second['id']}/move", {'direction': 'up'}).status_code, 200)
        self.assertEqual(order(), ['A', 'B'])
        self.assertEqual(self.mutate('put', f"/api/thesaurus/{second['id']}/move", {'direction': 'x'}).status_code, 422)

    def test_pictogram_upload_replace_rename_delete(self):
        png = b'\x89PNG\r\n\x1a\n' + b'0' * 20
        def send(data, name='a.png'):
            return self.mutate('put', '/api/thesaurus/5/pictogram', content_type='multipart/form-data',
                               data={'file': (io.BytesIO(data), name)})
        self.assertEqual(send(png).status_code, 403)
        self.login('admin')
        item = next(i for i in self.client.get('/api/thesaurus').json['items'] if i['id'] == 5)
        self.assertEqual(item['reference'], 'ref.thematiques')
        self.assertEqual(self.client.get('/api/thesaurus/5/pictogram').status_code, 404)
        self.assertEqual(send(b'pas un png').status_code, 422)
        self.assertEqual(send(png).status_code, 204)
        self.assertEqual(self.client.get('/api/thesaurus/5/pictogram').data, png)
        self.assertEqual(send(png + b'1').status_code, 204)
        self.assertEqual(self.client.get('/api/thesaurus/5/pictogram').data, png + b'1')
        self.assertEqual(self.mutate('put', '/api/thesaurus/5', {'label': 'Nouveau nom'}).status_code, 200)
        self.assertEqual(self.client.get('/api/thesaurus/5/pictogram').data, png + b'1')
        self.assertEqual(self.mutate('delete', '/api/thesaurus/5/pictogram').status_code, 204)
        self.assertEqual(self.mutate('delete', '/api/thesaurus/5/pictogram').status_code, 404)
        self.assertEqual(send(png).status_code, 204)
        self.assertEqual(self.mutate('put', '/api/thesaurus/5', {'label': 'a/b'}).status_code, 200)
        self.assertEqual(send(png).status_code, 422)
        self.assertEqual(self.mutate('put', '/api/thesaurus/1/pictogram', content_type='multipart/form-data',
                                     data={'file': (io.BytesIO(png), 'a.png')}).status_code, 204)

    def test_pictogram_kept_when_database_refuses_change(self):
        """Renommage vers un libellé pris ou suppression d'un terme référencé : le PNG reste en place."""
        png = b'\x89PNG\r\n\x1a\n' + b'0' * 20
        self.login('admin')
        self.assertEqual(self.mutate('put', '/api/thesaurus/5/pictogram', content_type='multipart/form-data',
                                     data={'file': (io.BytesIO(png), 'a.png')}).status_code, 204)
        label = next(i for i in self.client.get('/api/thesaurus').json['items'] if i['id'] == 5)['label']
        other = next(i for i in self.client.get('/api/thesaurus').json['items'] if i['id'] == 6)['label']
        self.assertEqual(self.mutate('put', '/api/thesaurus/5', {'label': other}).status_code, 409)
        self.assertEqual(self.client.get('/api/thesaurus/5/pictogram').data, png)
        category = next(i for i in self.client.get('/api/thesaurus').json['items'] if i['code'] == 'ref.thematiques')
        self.assertEqual(self.mutate('put', f"/api/thesaurus/{category['id']}/pictogram", content_type='multipart/form-data',
                                     data={'file': (io.BytesIO(png), 'a.png')}).status_code, 204)
        self.assertEqual(self.mutate('delete', f"/api/thesaurus/{category['id']}").status_code, 409)
        self.assertEqual(self.client.get(f"/api/thesaurus/{category['id']}/pictogram").data, png)
        self.assertEqual(label, next(i for i in self.client.get('/api/thesaurus').json['items'] if i['id'] == 5)['label'])

    def test_thesaurus_update_label(self):
        path = '/api/thesaurus/1'
        self.assertEqual(self.mutate('put', path, {'label': 'Renommé'}).status_code, 403)
        self.login('admin')
        before = next(item for item in self.client.get('/api/thesaurus').json['items'] if item['id'] == 1)
        response = self.mutate('put', path, {'label': 'Renommé'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json, {**before, 'label': 'Renommé'})
        self.assertEqual(self.mutate('put', path, {'label': ''}).status_code, 422)
        self.assertEqual(self.mutate('put', path, {'label': 'x' * 81}).status_code, 422)
        self.assertEqual(self.mutate('put', path, {'label': 'Renommé', 'code': 'changed'}).status_code, 422)
        self.assertEqual(self.mutate('put', '/api/thesaurus/99999', {'label': 'Absent'}).status_code, 404)
        duplicate = self.mutate('post', '/api/thesaurus', {'label': 'Autre entrée', 'reference': 'ref.thematiques'})
        self.assertEqual(duplicate.status_code, 201)
        self.assertEqual(self.mutate('put', path, {'label': 'Autre entrée'}).status_code, 409)

    def test_pages_revisions_and_sanitization(self):
        directory = Path(self.settings['paths']['pages']) / 'notice'
        directory.mkdir(parents=True)
        (directory / 'current.md').write_text('Ancienne notice')
        self.assertEqual(self.client.get('/api/pages/notice').json['contenu'], 'Ancienne notice')
        self.assertEqual(self.mutate('put', '/api/pages/notice', {'contenu': 'Test'}).status_code, 403)
        self.login('admin')
        response = self.mutate('put', '/api/pages/notice', {'contenu': '# Nouveau\n<script>alert(1)</script>[clic](javascript:alert(1))'})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('<script', response.json['html'])
        self.assertNotIn('javascript:', response.json['html'])
        self.assertEqual((directory / 'current.md').read_text(), response.json['contenu'])
        revision = next(directory.glob('rev_*.md'))
        self.assertEqual(revision.read_text(), 'Ancienne notice')
        self.assertEqual(len(list((Path(self.settings['paths']['pages']) / 'notice').glob('rev_*.md'))), 1)
        self.assertEqual(self.client.get('/api/pages/bad.name').status_code, 404)

    def test_export_missing_files_and_odt_xml(self):
        from animmalle.models import Media
        material = self.mutate('post', '/api/media', self.material_data()).json
        with self.db() as db:
            db.get(Media, material['id']).url = '/outside/nonexistent.pdf'
            db.commit()
        data = self.animation_data()
        data['sequences'][0]['materiel'] = [material['id']]
        item = self.mutate('post', '/api/animations', data).json
        response = self.client.get(f"/api/animations/{item['id']}/download")
        from xml.etree import ElementTree
        with ZipFile(io.BytesIO(response.data)) as archive:
            names = archive.namelist()
            self.assertFalse([name for name in names if name.endswith('.json')])
            odt = next(name for name in names if name.endswith('.odt'))
            with ZipFile(io.BytesIO(archive.read(odt))) as document:
                ElementTree.fromstring(document.read('content.xml'))
                ElementTree.fromstring(document.read('styles.xml'))
                self.assertEqual(document.infolist()[0].filename, 'mimetype')
                self.assertEqual(document.infolist()[0].compress_type, 0)

    def test_export_includes_outils_in_sequences(self):
        outil = self.mutate('post', '/api/outils', {'nom': 'Un outil <b>', 'fk_type_outil_id': 7, 'difficulte_id': 8,
                                                  'description': '<p>desc</p>', 'variante': '<p>une variante</p>',
                                                  'materiel': '<p>du matériel</p>'}).json
        data = self.animation_data()
        data['sequences'][0]['outils'] = [outil['id']]
        item = self.mutate('post', '/api/animations', data).json
        response = self.client.get(f"/api/animations/{item['id']}/download")
        from xml.etree import ElementTree
        with ZipFile(io.BytesIO(response.data)) as archive:
            odt = next(name for name in archive.namelist() if name.endswith('.odt'))
            with ZipFile(io.BytesIO(archive.read(odt))) as document:
                content = document.read('content.xml').decode()
        ElementTree.fromstring(content)
        for expected in ('OUTIL FACILITATEUR', 'Un outil &lt;b&gt;', 'VARIANTE', 'une variante', 'MATÉRIEL', 'du matériel'):
            self.assertIn(expected, content)

    def test_general_search_and_words(self):
        outil = self.mutate('post', '/api/outils', {'nom': 'Cartes du castor', 'fk_type_outil_id': 7, 'difficulte_id': 8,
                                                  'description': '<p>Un jeu de cartes</p>', 'variante': '', 'materiel': ''}).json
        media = self.mutate('post', '/api/media', {'nom': 'Photo de loutre', 'fk_type_mat_id': 6, 'thematiques': [5],
                                                  'description': '<p>Le castor et la loutre au bord de l’eau</p>'}).json
        data = self.animation_data()
        data.update(titre='Les rivières', description='<p>Découverte du milieu</p>')
        data['sequences'][0].update(titre='Intro', description='<p>Les enfants construisent un barrage pour le castor</p>',
                                    outils=[outil['id']], materiel=[media['id']])
        response = self.mutate('post', '/api/animations', data)
        self.assertEqual(response.status_code, 201, response.json)
        item = response.json
        other = self.mutate('post', '/api/animations', {**self.animation_data(), 'titre': 'Autre'}).json
        # Tri explicite par nom (A→Z, Z→A) ; valeur inconnue refusée.
        titles = lambda **args: [row['titre'] for row in self.client.get('/api/animations', query_string=args).json['items']]
        self.assertEqual(titles(tri='nom'), sorted(titles(tri='nom')))
        self.assertEqual(titles(tri='nom', ordre='desc'), titles(tri='nom')[::-1])
        self.assertEqual(self.client.get('/api/animations', query_string={'tri': 'x'}).status_code, 422)
        # Les mots sont combinés par ET, sans ordre ni adjacence, dans toutes les listes.
        self.assertEqual(self.client.get('/api/animations', query_string={'q': ' rivières   milieu '}).json['total'], 1)
        self.assertEqual(self.client.get('/api/animations', query_string={'q': 'rivières zzz'}).json['total'], 0)
        # Casse et accents sont ignorés, dans les deux sens.
        self.assertEqual(self.client.get('/api/animations', query_string={'q': 'RIVIERES milieu'}).json['total'], 1)
        self.assertEqual(self.client.get('/api/animations', query_string={'q': 'rivIÈres'}).json['total'], 1)
        self.assertEqual(self.client.get('/api/media?q=loutre+castor').json['total'], 1)
        self.assertEqual(self.client.get('/api/media?q=loutre+zzz').json['total'], 0)
        self.assertEqual(self.client.get('/api/outils?q=jeu++castor').json['total'], 1)
        self.assertEqual(self.client.get('/api/outils?q=jeu&q=castor').json['total'], 1)
        # La recherche générale couvre séquences, outils et médias rattachés.
        response = self.client.get('/api/search?q=jeu+castor+barrage')
        self.assertEqual((response.json['kind'], response.json['terms']), ('animations', ['jeu', 'castor', 'barrage']))
        self.assertEqual([entry['id'] for entry in response.json['items']], [item['id']])
        self.assertEqual(response.json['counts'], {'animations': 1, 'outils': 0, 'media': 0})
        response = self.client.get('/api/search?q=castor+loutre')
        self.assertEqual(response.json['counts'], {'animations': 1, 'outils': 0, 'media': 1})
        self.assertEqual([entry['id'] for entry in response.json['items']], [item['id']])
        self.assertEqual(response.json['items'][0]['debut'], 'Découverte du milieu')
        sources = {extract['source'] for extract in response.json['items'][0]['extraits']}
        self.assertNotIn('Description', sources)
        self.assertIn('Média « Photo de loutre » · Description', sources)
        self.assertTrue(all('castor' in extract['text'].casefold() or 'loutre' in extract['text'].casefold()
                            for extract in response.json['items'][0]['extraits']))
        response = self.client.get('/api/search?q=castor&kind=outils')
        self.assertEqual([entry['id'] for entry in response.json['items']], [outil['id']])
        self.assertEqual(response.json['counts'], {'animations': 1, 'outils': 1, 'media': 1})
        self.assertEqual(response.json['items'][0]['debut'], 'Un jeu de cartes')
        self.assertEqual(response.json['items'][0]['extraits'], [])
        long = self.mutate('post', '/api/outils', {'nom': 'Long', 'fk_type_outil_id': 7, 'difficulte_id': 8, 'variante': '', 'materiel': '',
                                                  'description': ''.join(f'<p>ligne {n}</p>' for n in range(1, 7)) + '<p>le zorglub final</p>'}).json
        response = self.client.get('/api/search?q=zorglub&kind=outils')
        self.assertEqual(response.json['items'][0]['debut'], 'ligne 1\nligne 2\nligne 3\nligne 4')
        self.assertEqual([e['text'] for e in response.json['items'][0]['extraits']], ['ligne 5 ligne 6 le zorglub final'])
        self.mutate('delete', f"/api/outils/{long['id']}")
        response = self.client.get('/api/search?q=castor&kind=media')
        self.assertEqual([entry['id'] for entry in response.json['items']], [media['id']])
        self.assertIn('castor', response.json['items'][0]['extraits'][0]['text'])
        self.assertNotIn('<p>', response.json['items'][0]['extraits'][0]['text'])
        # Les filtres propres à un onglet n'altèrent pas les compteurs des autres.
        response = self.client.get('/api/search?q=castor&kind=outils&type=6')
        self.assertEqual((response.json['total'], response.json['counts']['outils']), (0, 1))
        self.assertEqual(self.client.get('/api/search?q=castor&kind=animations&statut=1').json['total'], 0)
        self.assertEqual(self.client.get('/api/search?q=castor&kind=animations&tag=5').json['total'], 1)
        self.assertEqual(self.client.get('/api/search?q=castor&kind=animations&tag=2').json['total'], 0)
        # Sans mot, ou avec des paramètres invalides.
        self.assertEqual(self.client.get('/api/search?q=+').json['counts'], {'animations': 0, 'outils': 0, 'media': 0})
        self.assertEqual(self.client.get('/api/search?q=a&kind=x').status_code, 422)
        self.assertEqual(self.client.get('/api/search?q=' + '+'.join(str(n) for n in range(11))).status_code, 422)
        self.assertEqual(self.client.get('/api/search?q=' + 'a' * 101).status_code, 422)
        # Les animations privées d'un autre auteur restent invisibles.
        self.login('bob')
        self.assertEqual(self.client.get('/api/search?q=barrage').json['total'], 0)
        self.assertEqual(other['titre'], 'Autre')

    def test_media_list_order_tags_sort_and_exclusions(self):
        """Fige l'ordre des médias : pertinence des tags puis nom, tri explicite, exclusions."""
        with self.db() as db:
            db.add_all([Thesaurus(id=301, label='Rivière', reference='ref.thematiques', code=''),
                        Thesaurus(id=302, label='Forêt', reference='ref.thematiques', code='')])
            db.commit()
        for nom, tags in (('Zeta', [301, 302]), ('Alpha', [301]), ('Beta', [302]), ('Gamma', []), ('Delta', [301, 302])):
            response = self.mutate('post', '/api/media', {'nom': nom, 'fk_type_mat_id': 6, 'thematiques': tags})
            self.assertEqual(response.status_code, 201, response.json)

        def listed(path):
            items = self.client.get('/api/media?' + path).json['items']
            return [(row['nom'], row['pertinence']['matched']) for row in items]
        everything = [('Alpha', 0), ('Beta', 0), ('Delta', 0), ('Gamma', 0), ('Zeta', 0)]
        self.assertEqual(listed(''), everything)
        self.assertEqual(listed('tag=301&tag=302'), [('Delta', 2), ('Zeta', 2), ('Alpha', 1), ('Beta', 1)])
        self.assertEqual(listed('tag=301'), [('Alpha', 1), ('Delta', 1), ('Zeta', 1)])
        # Avec un tri explicite, la pertinence n'influe plus sur l'ordre.
        self.assertEqual(listed('tag=301&tag=302&tri=nom'), [('Alpha', 1), ('Beta', 1), ('Delta', 2), ('Zeta', 2)])
        self.assertEqual(listed('tag=301&tag=302&tri=nom&ordre=desc'), [('Zeta', 2), ('Delta', 2), ('Beta', 1), ('Alpha', 1)])
        self.assertEqual(listed('non_tag=301'), [('Beta', 0), ('Gamma', 0)])
        self.assertEqual(listed('tag=302&non_tag=301'), [('Beta', 1)])
        self.assertEqual(listed('tag=301&non_tag=301'), [])
        self.assertEqual(listed('non_type=6'), [])
        self.assertEqual(listed('type=6&tag=302'), [('Beta', 1), ('Delta', 1), ('Zeta', 1)])
        page = self.client.get('/api/media?tag=301&tag=302&page=2&page_size=2').json
        self.assertEqual((page['total'], [row['nom'] for row in page['items']]), (4, ['Alpha', 'Beta']))
        neighbors = self.client.get(f"/api/media/{self.client.get('/api/media?tag=301&tag=302').json['items'][1]['id']}/neighbors?tag=301&tag=302").json
        self.assertEqual((neighbors['position'], neighbors['total']), (2, 4))
        self.assertIsInstance(neighbors['previous'], int)
        self.assertIsInstance(neighbors['next'], int)

    def test_animation_neighbors(self):
        first = self.create_animation()
        data = self.animation_data()
        data['titre'] = 'Zèbre'
        second = self.mutate('post', '/api/animations', data).json
        ids = [first['id'], second['id']]
        titles = {first['id']: self.animation_data()['titre'], second['id']: 'Zèbre'}
        order = sorted(ids, key=lambda key: titles[key])
        result = self.client.get(f'/api/animations/{order[0]}/neighbors').json
        self.assertTrue(result['found'])
        self.assertIsNone(result['previous'])
        self.assertEqual(result['next']['id'], order[1])
        self.assertEqual((result['position'], result['total']), (1, 2))
        result = self.client.get(f'/api/animations/{order[1]}/neighbors').json
        self.assertEqual(result['previous']['id'], order[0])
        self.assertIsNone(result['next'])
        filtered = self.client.get(f'/api/animations/{order[0]}/neighbors?q=Zèbre').json
        self.assertFalse(filtered['found'])
        self.assertEqual(self.client.get('/api/animations/inconnue/neighbors').json['found'], False)

    def test_search_stats_authors_errors(self):
        self.create_animation()
        response = self.client.get('/api/animations?tag=5&page_size=1')
        self.assertEqual(response.json['items'][0]['pertinence']['matched'], 1)
        self.assertEqual(response.json['items'][0]['duree_minutes'], 10)
        self.assertEqual((response.json['duree_min'], response.json['duree_max']), (10, 10))
        self.assertEqual(response.json['items'][0]['fk_duree_id'], 1)
        self.assertEqual(self.client.get('/api/animations?tag=999').json['total'], 0)
        for query, total in (('duree_min=10&duree_max=10', 1), ('duree_min=5&duree_max=15', 1), ('duree_min=11', 0),
                             ('duree_max=9', 0), ('duree_min=0', 1)):
            self.assertEqual(self.client.get(f'/api/animations?{query}').json['total'], total, query)
        self.assertEqual(self.client.get('/api/animations?duree_min=x').status_code, 422)
        self.assertEqual(self.client.get('/api/animations?page_size=0').status_code, 422)
        # `statut` et `non_statut` : mêmes messages pour les mêmes entrées invalides.
        for name in ('statut', 'non_statut'):
            for value, message in (('x', 'Entier requis.'), ('', 'Entier requis.'), ('0', 'Valeur hors limites.'),
                                   ('-1', 'Valeur hors limites.'), ('99', 'Valeur hors limites.')):
                response = self.client.get('/api/animations', query_string={name: value})
                self.assertEqual((response.status_code, response.json['error']['fields']), (422, {name: [message]}), (name, value))
            self.assertEqual(self.client.get(f'/api/animations?{name}=3').status_code, 200)
        self.assertEqual(self.client.get('/api/media?type=no').status_code, 422)
        stats = self.client.get('/api/stats').json
        self.assertEqual(stats['dates'][-1][:7], datetime.now().strftime('%Y-%m'))
        self.assertEqual((stats['y_anim_all'][-1], stats['y_anim_valid'][-1], stats['y_anim_unvalid'][-1]), (1, 0, 1))
        self.assertEqual((stats['y_mat_peda'][-1], stats['y_outil'][-1]), (0, 0))
        self.assertEqual(len(stats['connexions']), len(stats['dates']))
        self.assertEqual(self.client.get('/api/authors?q=ali').json['items'], ['alice'])
        self.assertEqual(self.client.get('/api/media/999').status_code, 404)
        self.assertEqual(self.client.get('/api/health').json['status'], 'ok')
        self.assertEqual(self.client.get('/installation/config_principal.yaml').status_code, 404)

    def test_comment_notifies_animation_creator(self):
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
        self.login('bob')
        # Un administrateur désigné ici et un administrateur de l'annuaire (connecté à la création du premier).
        self.external_account(email='chef@exemple.org', role='administrateur', nom='Chef')
        with self.db() as db:
            for name in ('admin', 'bob'):  # bob, animateur, ne doit rien recevoir
                db.get(Utilisateur, self.account_id(name)).email = f'{name}@test.org'
            db.commit()
        self.login('alice')
        data = {**self.animation_data(), 'titre': 'Les <loups>', 'description': '<p>Première</p><p>Seconde &amp; fin</p>'}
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
            rich = ('<p style="text-align: center"><strong>Gras</strong> <em>italique</em> <i class="pi pi-star"></i></p>'
                    '<blockquote><p>Cité</p></blockquote><table><tbody><tr><th><p>Titre</p></th></tr>'
                    '<tr><td colspan="2"><p>Case</p></td></tr></tbody></table><ul><li><p>Puce</p></li></ul>')
            formatted = richmail.render(rich + '<script>alert(1)</script>')
            for expected in ('<strong>Gras</strong>', '<em>italique</em>', 'margin: 0 0 0.5em; text-align:center',
                             '<blockquote style="', '“', '”', '<table style="border-collapse: collapse',
                             '<th style="border: 1px solid', '<td colspan="2" style="border', '<p style="margin: 0">Case',
                             '<ul style="', 'Puce'):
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
        with self.db() as db:
            account = db.get(Utilisateur, self.account_id('alice'))
            account.email, account.role = 'alice@test.org', 'administrateur'
            db.commit()
        self.app.extensions['settings']['mail'] = {
            'enabled': True, 'host': 'smtp.test', 'port': 587, 'starttls': True, 'sender': 'app@test.org'}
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
        self.login('admin')
        self.app.extensions['settings']['mail'] = {
            'enabled': True, 'host': 'smtp.test', 'port': 587, 'starttls': True,
            'sender': 'app@test.org', 'recipients': ['admin@test.org']}
        with patch('animmalle.notifications.smtplib.SMTP') as smtp:
            response = self.mutate('put', '/api/pages/notice', {'contenu': 'Notice'})
            self.assertEqual(response.json['notification'], 'sent')
            smtp.return_value.__enter__.return_value.send_message.assert_called_once()
        with patch('animmalle.notifications.smtplib.SMTP', side_effect=OSError):
            response = self.mutate('put', '/api/pages/notice', {'contenu': 'Autre notice'})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json['notification'], 'failed')
        self.app.extensions['settings']['mail'].update(use_ssl=True, starttls=False, port=465)
        with patch('animmalle.notifications.smtplib.SMTP') as plain, patch('animmalle.notifications.smtplib.SMTP_SSL') as secure:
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

    def test_ldap_bind_filter_groups_and_directory(self):
        from animmalle.auth import authenticate
        config = yaml.safe_load((ROOT / 'installation/config_principal.example.yaml').read_text())['auth']
        self.app.extensions['settings']['auth'] = config
        entry = MagicMock()
        entry.entry_attributes_as_dict = {'cn': ['Alice Nom'], 'memberOf': ['CN=Administrateurs,OU=Groupes,DC=example,DC=org']}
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
        self.app.extensions['settings']['auth'] = self.settings['auth']
        response = self.client.get('/api/users?q=al')
        self.assertEqual(response.json['items'], ['alice'])
        self.assertEqual(self.client.get('/api/users?q=a').status_code, 422)

    def test_ldap_without_tls_authentication_and_directory(self):
        from animmalle.auth import authenticate, directory_users
        config = yaml.safe_load((ROOT / 'installation/config_principal.example.yaml').read_text())['auth']
        config['ldap'].update(ssl=False, start_tls=False, port=389,
                              service_bind_dn='reader', service_password='test')
        self.app.extensions['settings']['auth'] = config
        entry = MagicMock()
        entry.entry_attributes_as_dict = {'cn': ['Alice'], 'memberOf': []}
        entry.__getitem__.return_value = 'Alice'
        with self.app.app_context(), patch('ldap3.Connection') as factory, patch('ldap3.Server') as server, patch('ldap3.Tls') as tls:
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
        import ldap3
        from werkzeug.exceptions import ServiceUnavailable
        from animmalle.auth import authenticate, directory_users
        config = yaml.safe_load((ROOT / 'installation/config_principal.example.yaml').read_text())['auth']
        config['ldap'].update(ssl=False, service_bind_dn='reader', service_password='test')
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
        import ssl
        from animmalle.auth import directory_tls
        with patch('ldap3.Tls') as tls:
            directory_tls({'ca_certs_file': '/test/authority.pem'})
            tls.assert_called_once_with(validate=ssl.CERT_REQUIRED, ca_certs_file='/test/authority.pem')

    def test_configuration_validation(self):
        import runpy
        with patch('animmalle.config.load_settings', return_value=load_settings(self.config_path)):
            config = runpy.run_path(str(ROOT / 'backend/gunicorn.conf.py'))
            self.assertEqual(config['bind'], '127.0.0.1:8000')
            self.assertEqual(config['forwarded_allow_ips'], '')
        settings = copy.deepcopy(self.settings)
        settings['proxy']['x_for'] = True
        self.config_path.write_text(yaml.safe_dump(settings))
        with self.assertRaises(ValueError):
            load_settings(self.config_path)
        settings = copy.deepcopy(self.settings)
        settings['paths']['uploads'] = 'ancien_animalle/static/upload'
        self.config_path.write_text(yaml.safe_dump(settings))
        with self.assertRaises(ValueError):
            load_settings(self.config_path)


    def test_banners_and_taxhub_settings(self):
        def load(**change):
            settings = copy.deepcopy(self.settings)
            for section, values in change.items():
                settings.setdefault(section, {}).update(values)
            self.config_path.write_text(yaml.safe_dump(settings))
            return load_settings(self.config_path)
        self.assertEqual(load()['paths']['banners'], Path(self.settings['paths']['banners']).resolve())
        del self.settings['paths']['banners']
        self.assertEqual(load()['paths']['banners'], (ROOT / 'backend/bannières').resolve())
        self.assertEqual(load(paths={'banners': 'backend/autres'})['paths']['banners'], (ROOT / 'backend/autres').resolve())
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

    def test_taxhub_disabled_answers_503(self):
        self.client.application.extensions['settings']['taxhub'] = {'api_url': ''}
        self.login('alice')
        self.assertFalse(self.client.get('/api/files/config').json['taxhub_enabled'])
        for url in ('/api/taxhub/taxa?q=sala', '/api/taxhub/taxa/92', '/api/taxhub/taxa/92/media'):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 503, url)
        self.assertEqual(self.mutate('post', '/api/taxhub/import', {'cd_ref': 92, 'id_media': 5, 'fk_type_mat_id': 6}).status_code, 503)
        self.client.application.extensions['settings']['taxhub'] = {'api_url': 'https://t.test'}
        self.assertTrue(self.client.get('/api/files/config').json['taxhub_enabled'])


if __name__ == '__main__':
    unittest.main()
