"""Base commune des tests d'API : application jetable (SQLite ou PostgreSQL isolé), connexion et jeton CSRF."""

import hashlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import yaml
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import sessionmaker
from werkzeug.security import generate_password_hash

from animmalle import create_app, search
from animmalle.config import load_database_url
from animmalle.models import APPLICATION_TABLES, Base, Thesaurus, Utilisateur

ROOT = Path(__file__).resolve().parents[2]


def sample(extension, tag=b''):
    """Contenu minimal valide pour `extension` (le contrôle de contenu à l'upload refuse les fichiers factices).

    Paramètres :
        extension : extension du fichier à fabriquer (odt, ods, odp, zip, docx, xlsx, pptx, pdf, mp4, avi, wma, mp3).
        tag : octets ajoutés pour obtenir un contenu (donc une empreinte) distinct.

    Retourne :
        le contenu du fichier (octets).
    """
    if extension in {'odt', 'ods', 'odp', 'zip'}:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            archive.writestr('mimetype', b'application/vnd.oasis.opendocument.text')
            archive.writestr('tag', tag)
        return buffer.getvalue()
    if extension in {'docx', 'xlsx', 'pptx'}:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            archive.writestr('[Content_Types].xml', b'<Types/>')
            archive.writestr({'docx': 'word', 'xlsx': 'xl', 'pptx': 'ppt'}[extension] + '/document.xml', tag)
        return buffer.getvalue()
    heads = {
        'pdf': b'%PDF-1.4 ',
        'mp4': b'\x00\x00\x00\x18ftypmp42',
        'avi': b'RIFF\x00\x00\x00\x00AVI LIST',
        'wma': bytes.fromhex('3026b2758e66cf11'),
        'mp3': b'ID3\x03',
    }
    return heads[extension] + tag


class ApiTestCase(unittest.TestCase):
    """Base des tests d'API : application Flask jetable, utilisateurs locaux `admin`, `alice` et `bob`, thésaurus
    minimal.

    Avec `ANIMMALLE_TEST_POSTGRES=1`, chaque test s'exécute dans un schéma PostgreSQL isolé créé par la migration réelle
    (les données publiques sont comparées avant et après) ; sinon SQLite jetable.
    """

    @classmethod
    def setUpClass(cls):
        """Calcule le hachage du mot de passe de test et, sur PostgreSQL, l'empreinte initiale des données publiques.

        Retourne :
            rien.
        """
        cls.password_hash = generate_password_hash('test-password')
        if os.environ.get('ANIMMALLE_TEST_POSTGRES') == '1':
            cls.original_snapshot = cls.public_snapshot()

    @classmethod
    def public_snapshot(cls):
        """Empreinte en lecture seule des tables de la base publique et liste des schémas de test restants.

        Retourne :
            le couple (empreinte SHA-256, noms des schémas `test_api_*`).
        """
        engine = create_engine(load_database_url(), hide_parameters=True)
        try:
            with engine.connect() as connection, connection.begin():
                connection.execute(text('SET TRANSACTION READ ONLY'))
                digest = hashlib.sha256()
                for name in sorted(set(Base.metadata.tables) - APPLICATION_TABLES):
                    rows = connection.execute(text(f'SELECT * FROM public.{name} ORDER BY id')).all()
                    digest.update(json.dumps([list(row) for row in rows], default=str, ensure_ascii=False).encode())
                schemas = (
                    connection.execute(
                        text(
                            'SELECT schema_name FROM information_schema.schemata '
                            "WHERE schema_name LIKE 'test_api_%' ORDER BY schema_name"
                        )
                    )
                    .scalars()
                    .all()
                )
                return digest.hexdigest(), schemas
        finally:
            engine.dispose()

    @classmethod
    def tearDownClass(cls):
        """Vérifie, sur PostgreSQL, que les données publiques et les schémas n'ont pas changé.

        Retourne :
            rien ; lève AssertionError en cas de modification.
        """
        if os.environ.get('ANIMMALLE_TEST_POSTGRES') == '1':
            if cls.public_snapshot() != cls.original_snapshot:
                raise AssertionError('Les données publiques ou les schémas temporaires ont changé.')

    def setUp(self):
        """Prépare une configuration, une base jetable et une application, puis connecte `alice`.

        Retourne :
            rien.
        """
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        settings = yaml.safe_load((ROOT / 'installation/config_principal.example.yaml').read_text())
        settings['backend'].update(secret_key='x' * 64, cookie_secure=False, sandbox='none')
        settings['public'] = {'frontend_url': 'http://front.test', 'api_url': 'http://api.test'}
        settings['auth'] = {
            'mode': 'local',
            'admin_groups': ['admin'],
            'users': [
                {
                    'login': name,
                    'name': name,
                    'groups': ['admin'] if name == 'admin' else [],
                    'password_hash': self.password_hash,
                }
                for name in ('admin', 'alice', 'bob')
            ],
        }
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

            spec = importlib.util.spec_from_file_location(
                'initial_api_test', ROOT / 'backend/migrations/versions/0001_initial.py'
            )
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
                """Active les clés étrangères SQLite à chaque connexion.

                Paramètres :
                    connection : connexion SQLite brute.
                    _ : enregistrement du pool (non utilisé).

                Retourne :
                    rien.
                """
                connection.execute('PRAGMA foreign_keys=ON')

            search.install(engine)  # `fold`, utilisée par les colonnes générées `recherche`.
            Base.metadata.create_all(engine)  # Uniquement base jetable de test.
            self.bind = engine
        self.app = create_app(self.config_path, engine=self.bind)
        self.app.config['TESTING'] = True
        if self.connection is not None:
            self.app.extensions['db_sessions'] = sessionmaker(
                self.connection, join_transaction_mode='create_savepoint', expire_on_commit=False
            )
        self.client = self.app.test_client()
        with self.db() as db:
            for key, family in enumerate(
                [
                    'ref.duree',
                    'ref.modalites',
                    'ref.approches',
                    'ref.type_seq',
                    'ref.thematiques',
                    'ref.type_mat',
                    'ref.type_outil',
                    'ref.difficulte',
                ],
                1,
            ):
                db.add(Thesaurus(id=100 + key, label='Catégorie ' + family, reference='', code=family))
                db.add(Thesaurus(id=key, label=family, reference=family, code='briseglace' if key == 7 else ''))
            if self.connection is not None:
                db.execute(text('ALTER SEQUENCE thesaurus_id_seq RESTART WITH 200'))
            db.commit()
        self.login('alice')

    def db(self):
        """Ouvre une session de base de données.

        Retourne :
            une nouvelle session SQLAlchemy.
        """
        return self.app.extensions['db_sessions']()

    def login(self, name):
        """Connecte un utilisateur local avec le mot de passe de test et mémorise le jeton CSRF.

        Paramètres :
            name : identifiant (`admin`, `alice` ou `bob`).

        Retourne :
            rien.
        """
        self.token = self.client.get('/api/auth/session').json['csrf_token']
        response = self.mutate('post', '/api/auth/login', {'login': name, 'password': 'test-password'})
        self.assertEqual(response.status_code, 200, response.json)
        self.token = response.json['csrf_token']

    def fetch(self, path, **kwargs):
        """GET dont la réponse est fermée (un fichier envoyé reste sinon ouvert : ResourceWarning).

        Paramètres :
            path : chemin de l'API.
            **kwargs : options transmises au client de test.

        Retourne :
            la réponse, corps déjà lu.
        """
        with self.client.get(path, **kwargs) as response:
            response.data  # noqa: B018 - lit et met en cache le corps avant la fermeture
            return response

    def mutate(self, method, path, json_data=None, **kwargs):
        """Requête d'écriture avec le jeton CSRF courant.

        Paramètres :
            method : méthode HTTP en minuscules (`post`, `put`, `delete`).
            path : chemin de l'API.
            json_data : corps JSON (facultatif).
            **kwargs : options transmises au client de test.

        Retourne :
            la réponse.
        """
        if json_data is not None:
            kwargs['json'] = json_data
        return getattr(self.client, method)(path, headers={'X-CSRF-Token': self.token}, **kwargs)

    def animation_data(self):
        """Données valides d'une animation avec une séquence.

        Retourne :
            un dictionnaire prêt à être envoyé à l'API.
        """
        return {
            'titre': 'Une animation',
            'statut': 3,
            'fk_duree_id': 1,
            'tags': [5, 5],
            'sequences': [
                {
                    'titre': 'Introduction',
                    'description': 'Texte <&>',
                    'duree_minutes': 10,
                    'fk_modalite_id': 2,
                    'fk_approche_id': 3,
                    'fk_type_seq_id': 4,
                    'materiel': [],
                }
            ],
        }

    def create_animation(self):
        """Crée une animation par l'API et vérifie le code 201.

        Retourne :
            l'animation créée (JSON).
        """
        response = self.mutate('post', '/api/animations', self.animation_data())
        self.assertEqual(response.status_code, 201, response.json)
        return response.json

    def material_data(self):
        """Données valides d'un média.

        Retourne :
            un dictionnaire prêt à être envoyé à l'API.
        """
        return {'nom': 'Un média', 'fk_type_mat_id': 6, 'thematiques': [5, 5]}

    def account_id(self, name):
        """Identifiant du compte portant un nom.

        Paramètres :
            name : nom d'affichage.

        Retourne :
            l'identifiant, ou None.
        """
        with self.db() as db:
            return db.scalar(select(Utilisateur.id).where(Utilisateur.nom == name))

    def external_account(
        self, email='ext@exemple.org', role='animateur', nom='Eva Externe', password='mot-de-passe-solide'
    ):
        """Crée un compte depuis l'administration et définit son mot de passe via le lien envoyé.

        Paramètres :
            email : adresse du compte.
            role : rôle du compte.
            nom : nom d'affichage.
            password : mot de passe à définir (None = ne pas utiliser le lien).

        Retourne :
            le couple (compte créé en JSON, jeton du lien).
        """
        self.login('admin')
        with patch('animmalle.notifications.send', return_value='sent') as send:
            response = self.mutate('post', '/api/accounts', {'nom': nom, 'email': email, 'role': role})
        self.assertEqual(response.status_code, 201, response.json)
        token = send.call_args.args[2].split('/mot-de-passe#')[1].split()[0]
        if password:
            self.assertEqual(
                self.mutate('post', '/api/auth/password/reset', {'token': token, 'password': password}).status_code, 204
            )
        return response.json, token

    def login_with(self, login, password, expected=200):
        """Tente une connexion avec des identifiants donnés et vérifie le code de réponse.

        Paramètres :
            login : identifiant saisi.
            password : mot de passe saisi.
            expected : code HTTP attendu.

        Retourne :
            la réponse.
        """
        self.token = self.client.get('/api/auth/session').json['csrf_token']
        response = self.mutate('post', '/api/auth/login', {'login': login, 'password': password})
        self.assertEqual(response.status_code, expected, response.json)
        if expected == 200:
            self.token = response.json['csrf_token']
        return response

    def enable_oidc(self, only=False):
        """Active OpenID dans la configuration et recrée le client de test sur la même base.

        Paramètres :
            only : active aussi `only_oidc_connexion`.

        Retourne :
            rien.
        """
        self.settings['auth']['oidc'] = {
            'provider_name': 'Échange',
            'discovery_url': 'https://idp.test/.well-known/openid-configuration',
            'client_id': 'cid',
            'client_secret': 'secret-oidc-test',
            'only_oidc_connexion': only,
        }
        self.config_path.write_text(yaml.safe_dump(self.settings))
        self.client = create_app(self.config_path, engine=self.app.extensions['db_engine']).test_client()
        self.client.application.config['TESTING'] = True
        self.client.application.extensions['db_sessions'] = self.app.extensions['db_sessions']
        self.token = self.client.get('/api/auth/session').json['csrf_token']
