"""Vérifications sans serveur et sans création de base."""

import importlib.util
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from alembic import command
from alembic.config import Config
from sqlalchemy import Column, ForeignKeyConstraint, Integer, MetaData, Table, create_engine, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session, configure_mappers
from sqlalchemy.schema import CreateTable, conv

from animmalle import search
from animmalle.config import CONFIG_PATH, load_database_url
from animmalle.models import APPLICATION_TABLES, Animation, Base, Commentaire, Media, OutilFacilitateur, Thesaurus

BACKEND = Path(__file__).resolve().parents[1]


class SchemaTests(unittest.TestCase):
    """Tests du schéma : modèles, migrations figées et configuration YAML."""

    def test_relationships_and_historical_nullability(self):
        """Relations des modèles et colonnes nullables héritées de l'historique."""
        configure_mappers()
        self.assertEqual(len(Base.metadata.tables), 16)
        self.assertTrue(OutilFacilitateur.__table__.c.difficulte_id.nullable)
        for name in ('localisation', 'variante', 'difficulte_id', 'materiel', 'fk_type_mat_outil_id'):
            self.assertNotIn(name, Media.__table__.c)
        self.assertFalse(Commentaire.__table__.c.fk_id_anim_id.nullable)
        self.assertTrue(Animation.sequences.property.viewonly)
        self.assertEqual(Animation.commentaires.property.back_populates, 'fk_id_anim')
        self.assertEqual(str(Animation.__table__.c.date_modif.server_default.arg), 'CURRENT_DATE')

    def test_frozen_migration_matches_models(self):
        """Les migrations rejouées donnent le même schéma que les modèles."""
        spec = importlib.util.spec_from_file_location('initial', BACKEND / 'migrations/versions/0001_initial.py')
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        metadata = MetaData()
        indexes = []

        def create_table(name, *items, **kwargs):
            """Remplace `op.create_table` : crée la table dans des métadonnées de comparaison.

            Paramètres :
                name : nom de la table.
                *items : colonnes et contraintes.
                **kwargs : options de `Table`.

            Retourne :
                rien.
            """
            Table(name, metadata, *items, **kwargs)

        with (
            patch.object(migration.op, 'f', side_effect=conv),
            patch.object(migration.op, 'create_table', side_effect=create_table),
            patch.object(migration.op, 'create_index', side_effect=lambda *a, **k: indexes.append(a)),
        ):
            migration.upgrade()
        self.apply_duration_migration(metadata, indexes)
        self.apply_position_migration(metadata)
        self.apply_media_migration(metadata, indexes)
        self.apply_search_migration(metadata, indexes)
        self.apply_author_migration(metadata, indexes)
        dialect = postgresql.dialect()
        self.assertEqual(set(metadata.tables) - {'utilisateur'}, set(Base.metadata.tables) - APPLICATION_TABLES)
        for name, table in Base.metadata.tables.items():
            if name in APPLICATION_TABLES:
                continue
            self.assertEqual(
                sorted(
                    line.strip().rstrip(',') for line in str(CreateTable(table).compile(dialect=dialect)).splitlines()
                ),
                sorted(
                    line.strip().rstrip(',')
                    for line in str(CreateTable(metadata.tables[name]).compile(dialect=dialect)).splitlines()
                ),
            )
        expected = {
            (i.name, t.name, tuple(c.name for c in i.columns))
            for t in Base.metadata.tables.values()
            if t.name not in APPLICATION_TABLES
            for i in t.indexes
        }
        self.assertEqual(expected, {(str(a[0]), a[1], tuple(a[2])) for a in indexes})

    def apply_duration_migration(self, metadata, indexes):
        """Rejoue la migration 0004 sur le schéma gelé de 0001 pour le comparer aux modèles.

        Paramètres :
            metadata : métadonnées de comparaison, modifiées en place.
            indexes : liste des index à comparer, modifiée en place.

        Retourne :
            rien.
        """
        spec = importlib.util.spec_from_file_location(
            'duree', BACKEND / 'migrations/versions/0004_duree_sequence_minutes.py'
        )
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        table = metadata.tables['sequence']

        def alter_column(_table, name, **kwargs):
            """Remplace `op.alter_column` : applique la nullabilité aux métadonnées de comparaison.

            Paramètres :
                _table : nom de la table (non utilisé).
                name : nom de la colonne.
                **kwargs : options, dont `nullable`.

            Retourne :
                rien.
            """
            table.c[name].nullable = kwargs['nullable']

        def drop_index(name, **kwargs):
            """Remplace `op.drop_index` : retire l'index de la liste de comparaison.

            Paramètres :
                name : nom de l'index.
                **kwargs : options (ignorées).

            Retourne :
                rien.
            """
            indexes[:] = [item for item in indexes if str(item[0]) != name]

        def drop_constraint(name, *args, **kwargs):
            """Remplace `op.drop_constraint` : retire la contrainte nommée de la table.

            Paramètres :
                name : nom de la contrainte.
                *args : arguments de `op.drop_constraint` (ignorés).
                **kwargs : options (ignorées).

            Retourne :
                rien.
            """
            table.constraints.discard(next(c for c in table.constraints if c.name == name))

        def drop_column(_table, name):
            """Remplace `op.drop_column` : retire la colonne de la table.

            Paramètres :
                _table : nom de la table (non utilisé).
                name : nom de la colonne.

            Retourne :
                rien.
            """
            table._columns.remove(table.c[name])

        with (
            patch.object(migration.op, 'add_column', side_effect=lambda _t, column: table.append_column(column)),
            patch.object(migration.op, 'get_bind', return_value=Mock(dialect=Mock())),
            patch.object(migration.op, 'execute'),
            patch.object(migration.op, 'alter_column', side_effect=alter_column),
            patch.object(migration.op, 'drop_index', side_effect=drop_index),
            patch.object(migration.op, 'drop_constraint', side_effect=drop_constraint),
            patch.object(migration.op, 'drop_column', side_effect=drop_column),
        ):
            migration.upgrade()

    def apply_position_migration(self, metadata):
        """Rejoue la migration 0007 (position des termes du thésaurus).

        Paramètres :
            metadata : métadonnées de comparaison, modifiées en place.

        Retourne :
            rien.
        """
        spec = importlib.util.spec_from_file_location(
            'position', BACKEND / 'migrations/versions/0007_position_thesaurus.py'
        )
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        table = metadata.tables['thesaurus']
        with (
            patch.object(migration.op, 'add_column', side_effect=lambda _t, column: table.append_column(column)),
            patch.object(migration.op, 'execute'),
        ):
            migration.upgrade()

    def apply_media_migration(self, metadata, indexes):
        """Rejoue la migration 0008 (séparation de mat_peda en media et outil_facilitateur).

        Paramètres :
            metadata : métadonnées de comparaison, modifiées en place.
            indexes : liste des index à comparer, modifiée en place.

        Retourne :
            rien.
        """
        spec = importlib.util.spec_from_file_location(
            'media', BACKEND / 'migrations/versions/0008_separation_media_outil.py'
        )
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)

        def create_table(name, *items, **kwargs):
            """Remplace `op.create_table` : crée la table dans des métadonnées de comparaison.

            Paramètres :
                name : nom de la table.
                *items : colonnes et contraintes.
                **kwargs : options de `Table`.

            Retourne :
                rien.
            """
            Table(name, metadata, *items, **kwargs)

        def drop_table(name):
            """Remplace `op.drop_table` : retire la table et ses index des éléments de comparaison.

            Paramètres :
                name : nom de la table.

            Retourne :
                rien.
            """
            metadata.remove(metadata.tables[name])
            indexes[:] = [item for item in indexes if item[1] != name]

        with (
            patch.object(migration.op, 'f', side_effect=conv),
            patch.object(migration.op, 'create_table', side_effect=create_table),
            patch.object(migration.op, 'create_index', side_effect=lambda *a, **k: indexes.append(a)),
            patch.object(migration.op, 'drop_table', side_effect=drop_table),
            patch.object(migration.op, 'execute'),
        ):
            migration.upgrade()

    def apply_search_migration(self, metadata, indexes):
        """Rejoue la migration 0013 (colonnes générées `recherche`) : leur SQL doit être celui des modèles.

        Paramètres :
            metadata : métadonnées de comparaison, modifiées en place.
            indexes : liste des index à comparer, modifiée en place.

        Retourne :
            rien.
        """
        spec = importlib.util.spec_from_file_location(
            'recherche', BACKEND / 'migrations/versions/0013_index_recherche_replie.py'
        )
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        with (
            patch.object(
                migration.op, 'add_column', side_effect=lambda t, column: metadata.tables[t].append_column(column)
            ),
            patch.object(migration.op, 'create_index', side_effect=lambda *a, **k: indexes.append(a)),
            patch.object(migration.op, 'execute'),
        ):
            migration.upgrade()
        self.assertEqual((migration.ACCENTED, migration.PLAIN), (search._ACCENTED, search._PLAIN))

    def apply_author_migration(self, metadata, indexes):
        """Rejoue la migration 0017 (compte auteur) ; `utilisateur` (table applicative) n'est qu'une référence.

        Paramètres :
            metadata : métadonnées de comparaison, modifiées en place.
            indexes : liste des index à comparer, modifiée en place.

        Retourne :
            rien.
        """
        spec = importlib.util.spec_from_file_location('auteur', BACKEND / 'migrations/versions/0017_auteur_compte.py')
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        Table('utilisateur', metadata, Column('id', Integer, primary_key=True))

        def create_foreign_key(name, table, referent, local, remote, **kwargs):
            """Remplace `op.create_foreign_key` : ajoute la clé étrangère à la table de comparaison.

            Paramètres :
                name : nom de la contrainte.
                table : table qui porte la clé.
                referent : table référencée.
                local : colonnes locales.
                remote : colonnes référencées.
                **kwargs : options de la contrainte (ex. `ondelete`).

            Retourne :
                rien.
            """
            metadata.tables[table].append_constraint(
                ForeignKeyConstraint(local, [f'{referent}.{column}' for column in remote], name=name, **kwargs)
            )

        with (
            patch.object(migration.op, 'f', side_effect=conv),
            patch.object(
                migration.op, 'add_column', side_effect=lambda t, column: metadata.tables[t].append_column(column)
            ),
            patch.object(migration.op, 'create_foreign_key', side_effect=create_foreign_key),
            patch.object(migration.op, 'create_index', side_effect=lambda *a, **k: indexes.append(a)),
        ):
            migration.upgrade()

    def test_search_columns_fold_like_python(self):
        """Sur SQLite (fonction `fold` Python), la colonne générée contient le texte replié des champs."""
        engine = create_engine('sqlite://')
        search.install(engine)
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            db.add(Thesaurus(id=1, label='Type', reference='ref.type_mat', code=''))
            db.add(Media(id=1, fk_type_mat_id=1, nom='Élan', description='Œuf de CHOUETTE', url=''))
            db.commit()
            self.assertEqual(db.scalar(select(Media.recherche)), 'elan œuf de chouette')
        engine.dispose()

    def test_offline_upgrade_and_downgrade_without_configuration(self):
        """Les migrations hors ligne n'exigent ni configuration ni connexion."""
        output = io.StringIO()
        config = Config(str(BACKEND / 'alembic.ini'), output_buffer=output)
        with patch('animmalle.config.load_database_url', side_effect=AssertionError('Connexion interdite')):
            command.upgrade(config, 'head', sql=True)
            command.downgrade(config, '0003_taxon_media:base', sql=True)
        sql = output.getvalue()
        self.assertEqual(sql.count('CREATE TABLE '), 22)
        self.assertEqual(sql.count('DROP TABLE '), 15)
        self.assertEqual(sql.count(' SERIAL '), 19)
        self.assertNotIn('datetime(', sql)
        self.assertIn('DEFAULT CURRENT_DATE', sql)
        self.assertIn('UNIQUE (fk_anim_id, fk_sequence_id)', sql)
        self.assertLess(sql.index('DROP TABLE commentaire'), sql.index('DROP TABLE animation'))

    def test_yaml_validation_and_secret_encoding(self):
        """Validation du YAML et encodage des secrets dans l'URL de connexion."""
        self.assertEqual(CONFIG_PATH, BACKEND.parent / 'installation/config_principal.yaml')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'config.yaml'
            path.write_text(
                'postgresql:\n  host: localhost\n  port: 5432\n  database: test\n'
                '  username: test\n  password: "a@b%/-secret"\n'
            )
            url = load_database_url(path)
            self.assertEqual(url.password, 'a@b%/-secret')
            self.assertNotIn('a@b%/-secret', str(url))
            path.write_text('postgresql:\n  port: true\n')
            with self.assertRaises(ValueError):
                load_database_url(path)
            path.write_text('!!python/object:builtins.object {}')
            with self.assertRaises(ValueError):
                load_database_url(path)


if __name__ == '__main__':
    unittest.main()


class SchemasEntreesTest(unittest.TestCase):
    """Tests des schémas d'entrée à petit contrat."""

    def erreurs(self, schema, data):
        """Charge des données invalides et renvoie les messages d'erreur.

        Paramètres :
            schema : schéma Marshmallow.
            data : données à charger.

        Retourne :
            les messages d'erreur par champ (échoue si aucune erreur n'est levée).
        """
        from marshmallow import ValidationError

        with self.assertRaises(ValidationError) as ctx:
            schema.load(data)
        return ctx.exception.messages

    def test_position_banniere(self):
        """Position de bannière : entier de 0 à 100 requis."""
        from animmalle.schemas import BannerPositionSchema

        attendu = {'position': ['Entier entre 0 et 100 requis.']}
        for valeur in (-1, 101, 5.0, '5', True, None):
            self.assertEqual(self.erreurs(BannerPositionSchema(), {'position': valeur}), attendu, valeur)
        self.assertEqual(self.erreurs(BannerPositionSchema(), {}), attendu)
        self.assertEqual(BannerPositionSchema().load({'position': 0, 'autre': 1}), {'position': 0})

    def test_direction(self):
        """Direction de déplacement : `up` ou `down`."""
        from animmalle.schemas import TagMoveSchema

        attendu = {'direction': ['Valeur attendue : up ou down.']}
        for valeur in ('left', None, 1):
            self.assertEqual(self.erreurs(TagMoveSchema(), {'direction': valeur}), attendu, valeur)
        self.assertEqual(self.erreurs(TagMoveSchema(), {}), attendu)
        self.assertEqual(TagMoveSchema().load({'direction': 'up'}), {'direction': 'up'})

    def test_import_taxhub(self):
        """Import TaxHub : `cd_ref` et `id_media` entiers."""
        from animmalle.schemas import TaxhubImportSchema

        attendu = {'id_media': ['cd_ref et id_media requis.']}
        for data in ({}, {'cd_ref': 1}, {'cd_ref': '1', 'id_media': 2}, {'cd_ref': True, 'id_media': 2}):
            self.assertEqual(self.erreurs(TaxhubImportSchema(), data), attendu, data)
        self.assertEqual(TaxhubImportSchema().load({'cd_ref': 1, 'id_media': 2}), {'cd_ref': 1, 'id_media': 2})

    def test_callback_oidc(self):
        """Retour OpenID : code et vérificateur PKCE valides."""
        from animmalle.schemas import OidcCallbackSchema

        bon = 'v' * 43
        for data in (
            {},
            {'code': 'c'},
            {'code': '', 'code_verifier': bon},
            {'code': 'c' * 2049, 'code_verifier': bon},
            {'code': 'c', 'code_verifier': 'court'},
            {'code': 1, 'code_verifier': bon},
        ):
            self.erreurs(OidcCallbackSchema(), data)
        self.assertEqual(
            OidcCallbackSchema().load({'code': 'c', 'code_verifier': bon}), {'code': 'c', 'code_verifier': bon}
        )
