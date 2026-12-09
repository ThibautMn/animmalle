"""Services métier : écritures testées sans HTTP, sur une base SQLite en mémoire."""

import unittest
from datetime import date

from flask import Flask, g
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from werkzeug.exceptions import Conflict, NotFound

from animmalle import search
from animmalle import services as svc
from animmalle.models import Base, Media, OutilFacilitateur, Thesaurus


class ServiceTests(unittest.TestCase):
    """Tests de la couche de services sur une base SQLite en mémoire."""

    def setUp(self):
        """Crée une base SQLite en mémoire, une session et un contexte de requête.

        Retourne :
            rien.
        """
        engine = create_engine('sqlite://')
        search.install(engine)
        Base.metadata.create_all(engine)
        self.session = Session(engine)
        context = Flask(__name__).test_request_context('/')
        context.push()
        self.addCleanup(context.pop)
        self.addCleanup(self.session.close)
        g.db = self.session

    def tag(self, label, reference='', code=''):
        """Crée un terme du thésaurus.

        Paramètres :
            label : libellé.
            reference : catégorie du terme (vide pour une catégorie).
            code : code de la catégorie.

        Retourne :
            le terme créé.
        """
        item = svc.create_tag({'label': label, 'reference': reference, 'code': code})
        self.session.flush()
        return item

    def test_get_missing_is_404(self):
        """La lecture d'un élément absent donne une erreur 404."""
        with self.assertRaises(NotFound):
            svc.get(Thesaurus, 99)

    def media(self, **data):
        """Crée un média de test avec son type.

        Paramètres :
            **data : champs qui remplacent ceux par défaut.

        Retourne :
            le média créé.
        """
        self.tag('Types', code='ref.type_mat')
        kind = self.tag('Photo', reference='ref.type_mat').id
        return svc.apply_fields(
            Media, {'nom': 'Photo', 'description': '', 'fk_type_mat_id': kind, **data}, None, url=''
        )

    def test_touch_and_apply_fields(self):
        """`apply_fields` crée l'élément et met à jour la date de modification."""
        item = self.media(description='')
        self.assertIsNotNone(item.id)
        self.assertEqual((item.nom, item.url, item.date_modif), ('Photo', '', date.today()))
        item.date_modif = date(2020, 1, 1)
        again = svc.apply_fields(Media, {'nom': 'Autre'}, item)
        self.assertIs(again, item)
        self.assertEqual((item.nom, item.date_modif), ('Autre', date.today()))

    def test_taxhub_fields(self):
        """Champs d'un média issu de TaxHub (nom, crédit)."""
        info = {'titre': '', 'auteur': 'A', 'source': '', 'licence': 'CC'}
        fields = svc.taxhub_fields(info, 'loup.v2.jpg', {'thematiques': [3]})
        self.assertEqual(
            fields, {'nom': 'loup.v2', 'fk_type_mat_id': None, 'description': 'Crédit : A - CC', 'thematiques': [3]}
        )
        empty = {'titre': 'T' * 150, 'auteur': '', 'source': '', 'licence': ''}
        fields = svc.taxhub_fields(empty, 'x.png', {})
        self.assertEqual((len(fields['nom']), fields['description'], fields['thematiques']), (100, '', []))

    def test_tool_type_code_is_unique_and_ascii(self):
        """Le code d'un type d'outil est en ASCII et unique."""
        self.tag('Cat', code='ref.type_outil')
        self.assertEqual(svc.tool_type_code('Jeu de Piste !'), 'jeu_de_piste')
        self.tag('Jeu de piste', reference='ref.type_outil', code='jeu_de_piste')
        self.assertEqual(svc.tool_type_code('Jeu de piste'), 'jeu_de_piste_2')
        self.assertEqual(svc.tool_type_code('???'), 'type_outil')

    def test_create_and_move_tags(self):
        """Création et déplacement des termes du thésaurus."""
        self.tag('Catégorie', code='ref.x')
        first, second, third = (self.tag(name, reference='ref.x') for name in ('A', 'B', 'C'))
        self.assertEqual([first.position, second.position, third.position], [0, 1, 2])
        order = lambda items: [item.label for item in items]  # noqa: E731
        self.assertEqual(order(svc.move_tag(third, 'up')), ['A', 'C', 'B'])
        self.assertEqual(order(svc.move_tag(third, 'up')), ['C', 'A', 'B'])
        self.assertEqual(order(svc.move_tag(third, 'up')), ['C', 'A', 'B'])  # déjà en tête
        self.assertEqual(order(svc.move_tag(third, 'down')), ['A', 'C', 'B'])

    def test_delete_category_in_use_is_refused(self):
        """La suppression d'une catégorie encore utilisée est refusée."""
        category = self.tag('Catégorie', code='ref.x')
        self.tag('Terme', reference='ref.x')
        with self.assertRaises(Conflict):
            svc.delete_tag(category)

    def test_delete_media_removes_it(self):
        """La suppression d'un média le retire de la base."""
        item = self.media()
        svc.delete_media(item)
        self.session.flush()
        self.assertIsNone(self.session.scalar(select(Media).where(Media.id == item.id)))

    def test_file_info_gives_extension_only(self):
        """`file_info` ne donne que l'extension du fichier."""
        item = OutilFacilitateur(url='dossier/Fiche.PDF')
        self.assertEqual(svc.file_info({}, item), {'has_file': True, 'extension': 'pdf'})
        self.assertEqual(svc.file_info({}, OutilFacilitateur(url='')), {'has_file': False, 'extension': ''})


if __name__ == '__main__':
    unittest.main()
