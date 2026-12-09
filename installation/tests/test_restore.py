"""Vérifier la conversion sans exécuter de SQL historique."""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend'))
from restore import (ADDED, HISTORICAL, RENAMED, SOURCE_ONLY, SOURCE_TABLES, convert_materials, head_revisions, read_dump,
                     statements, stored, values, validate)


class ConversionTests(unittest.TestCase):
    """Lecture, conversion et validation du dump historique, sans exécuter de SQL."""
    def test_escapes_unicode_null_and_empty(self):
        """L'analyse des valeurs gère accents, échappements, NULL et chaînes vides."""
        self.assertEqual(values(r"(1,'été; -- /* texte */','l\'outil','a\\b','x\ny','',NULL), (2,'l''outil')"),
                         [[1, 'été; -- /* texte */', "l'outil", 'a\\b', 'x\ny', '', None], [2, "l'outil"]])

    def test_comments_and_quoted_semicolon(self):
        """Le découpage ignore les commentaires et les points-virgules dans les chaînes."""
        self.assertEqual(list(statements("-- commentaire\n/*!40101 SET NAMES utf8 */; INSERT INTO `x` VALUES ('a; b');")),
                         ["INSERT INTO `x` VALUES ('a; b')"])

    def test_dump_without_generated_columns_is_accepted(self):
        """Un dump sans les colonnes générées (`recherche`, calculées par PostgreSQL) est accepté ; mat_peda devient media."""
        source = ''
        for name in sorted(SOURCE_TABLES):
            columns = SOURCE_ONLY.get(name) or [
                RENAMED[name][0] if name in RENAMED and column.name == RENAMED[name][1] else column.name
                for column in stored(HISTORICAL[name]) if column.name not in ADDED.get(name, ())]
            self.assertFalse([column for column in columns if column.startswith('recherche')])
            body = ',\n'.join(f'  `{column}` text' for column in columns)
            source += f'CREATE TABLE `{name}` (\n{body}\n) ENGINE=InnoDB;\n'
        # Une ligne par table à colonne générée : la validation ne doit pas l'exiger.
        source += "INSERT INTO `thesaurus` VALUES (1,'ref.type_mat','Photo','');\n"
        source += "INSERT INTO `mat_peda` VALUES (1,1,'n','','','',NULL,'','',NULL,NULL);\n"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'bdd.dump'
            path.write_text(source, encoding='utf-8')
            tables, _ = read_dump(path)
        self.assertEqual([row['id'] for row in tables['media']], [1])

    def test_target_revision_is_the_latest_migration(self):
        """La révision cible de l'import correspond à la dernière migration présente."""
        heads = head_revisions()
        self.assertEqual(len(heads), 1)
        versions = Path(__file__).resolve().parents[2] / 'backend' / 'migrations' / 'versions'
        self.assertTrue(any(heads[0] in path.read_text(encoding='utf-8') for path in versions.glob('*.py')))

    def test_invalid_inputs_are_rejected(self):
        """Les valeurs et instructions SQL non prises en charge ou incomplètes sont refusées."""
        for source in ["(1, NOW())", "('incomplet)", '(1),', '(0xFF)', '(1) DELETE']:
            with self.subTest(source=source), self.assertRaises(ValueError):
                values(source)
        for source in ["INSERT ('incomplet);", '/* incomplet', "/*! SET SQL_MODE='NO_BACKSLASH_ESCAPES' */;"]:
            with self.subTest(source=source), self.assertRaises(ValueError):
                list(statements(source))

    def test_mat_peda_is_split_into_media_and_tools(self):
        """mat_peda est séparée en médias et outils ; une liaison sur un outil est refusée."""
        row = dict(nom='n', description='', url='', localisation='', variante='', difficulte_id=None,
                   materiel='', date_modif=None, fk_type_mat_outil_id=None)
        tables = {'thesaurus': [dict(id=1, reference='ref.type_mat'), dict(id=2, reference='ref.type_outil')],
                  'mat_peda': [dict(row, id=10, fk_type_mat_id=1, fk_type_mat_outil_id=1),
                               dict(row, id=11, fk_type_mat_id=2, difficulte_id=3, variante='v')],
                  'rel_mat_peda_sequence': [dict(id=1, fk_mat_peda_id=10, fk_sequence_id=4)],
                  'rel_mat_peda_thematique': [dict(id=2, fk_mat_peda_id=10, fk_thes_id=1)]}
        next_ids = {'mat_peda': 12, 'rel_mat_peda_sequence': 2}
        convert_materials(tables, next_ids)
        self.assertEqual([r['id'] for r in tables['media']], [10])
        self.assertEqual(set(tables['media'][0]), {'id', 'fk_type_mat_id', 'nom', 'description', 'url', 'date_modif'})
        self.assertEqual(tables['outil_facilitateur'][0]['fk_type_outil_id'], 2)
        self.assertEqual(tables['outil_facilitateur'][0]['difficulte_id'], 3)
        self.assertEqual(tables['rel_media_sequence'], [dict(id=1, fk_media_id=10, fk_sequence_id=4)])
        self.assertNotIn('mat_peda', tables)
        self.assertEqual((next_ids['media'], next_ids['outil_facilitateur'], next_ids['rel_media_sequence']), (12, 12, 2))
        tables['rel_mat_peda_sequence'] = [dict(id=1, fk_mat_peda_id=11, fk_sequence_id=4)]
        tables.update(mat_peda=[dict(row, id=11, fk_type_mat_id=2)], rel_mat_peda_thematique=[])
        with self.assertRaisesRegex(ValueError, 'outil'):
            convert_materials(tables, {})

    def test_duplicate_and_orphan_rejected(self):
        """Une clé dupliquée ou une référence orpheline fait échouer la validation."""
        from animmalle.models import Base
        tables = {name: [] for name in Base.metadata.tables}
        tables['thesaurus'] = [dict(id=1, label='a', code='', reference='', position=0)] * 2
        with self.assertRaisesRegex(ValueError, 'dupliquée'):
            validate(tables)
        tables['thesaurus'] = []
        tables['rel_anim_tag'] = [dict(id=1, fk_anim_id='absente', fk_thes_id=1)]
        with self.assertRaisesRegex(ValueError, 'orpheline'):
            validate(tables)
