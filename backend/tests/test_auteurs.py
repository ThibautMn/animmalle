"""Droits fondés sur le compte de l'auteur et non sur son nom affiché (homonymes, lignes historiques)."""

from datetime import date
from unittest.mock import patch

from base import ApiTestCase
from sqlalchemy import select

from animmalle.auteurs import attach_legacy_authors
from animmalle.models import Animation, Commentaire, Utilisateur


class AuthorRightsTests(ApiTestCase):
    """Tests du rattachement des animations et commentaires à leur auteur, y compris les lignes historiques et les
    homonymes."""

    def add_homonym(self, login='alice2', name='alice'):
        """Crée un compte de l'annuaire portant le même nom qu'un autre compte.

        Paramètres :
            login : identifiant du nouveau compte.
            name : nom d'affichage partagé.

        Retourne :
            l'identifiant du compte créé.
        """
        with self.db() as db:
            account = Utilisateur(origine='annuaire', identifiant=login, nom=name)
            db.add(account)
            db.commit()
            return account.id

    def login_homonym(self, login='alice2', expected=200):
        """Connexion d'un compte de l'annuaire (LDAP simulé) portant le même nom que alice.

        Paramètres :
            login : identifiant du compte de l'annuaire.
            expected : code HTTP attendu.

        Retourne :
            la réponse de l'API.
        """
        with patch('animmalle.api.auth.authenticate', return_value={'name': 'alice', 'groups': []}):
            return self.login_with(login, 'x', expected)

    def add_legacy(self, key='hist', name='alice', status=3):
        """Insère une animation historique, sans compte rattaché.

        Paramètres :
            key : identifiant de l'animation.
            name : nom d'auteur enregistré.
            status : statut de l'animation.

        Retourne :
            rien.
        """
        with self.db() as db:
            db.add(
                Animation(
                    id=key,
                    titre='Historique',
                    statut=status,
                    description='',
                    auteurs=name,
                    pre_anim='',
                    post_anim='',
                    objectifs='',
                    public_specifique='',
                )
            )
            db.add(Commentaire(fk_id_anim_id=key, date=date.today(), auteur=name, commentaire='ancien'))
            db.commit()

    def test_creation_records_the_account(self):
        """La création d'une animation et d'un commentaire enregistre le compte de l'auteur."""
        key = self.create_animation()['id']
        comment = self.mutate('post', f'/api/animations/{key}/comments', {'commentaire': 'Bonjour'}).json
        with self.db() as db:
            alice = self.account_id('alice')
            self.assertEqual(db.get(Animation, key).fk_auteur_id, alice)
            self.assertEqual(db.get(Commentaire, comment['id']).fk_auteur_id, alice)

    def test_homonym_cannot_read_edit_or_delete(self):
        """Un homonyme ne peut ni lire, ni modifier, ni supprimer les contenus d'un autre auteur."""
        key = self.create_animation()['id']
        self.assertEqual(self.mutate('post', f'/api/animations/{key}/comments', {'commentaire': 'a'}).status_code, 201)
        self.add_homonym()
        self.login_homonym()
        self.assertEqual(self.client.get(f'/api/animations/{key}').status_code, 403)
        self.assertEqual(self.client.get('/api/animations').json['total'], 0)
        self.assertEqual(self.client.get('/api/home').json.get('mine', []), [])
        self.assertEqual(self.mutate('put', f'/api/animations/{key}', self.animation_data()).status_code, 403)
        self.assertEqual(self.mutate('delete', f'/api/animations/{key}').status_code, 403)
        self.login('admin')
        self.assertEqual(self.mutate('post', f'/api/animations/{key}/validate').status_code, 200)
        comment_id = self.client.get(f'/api/animations/{key}/comments').json['items'][0]['id']
        self.login_homonym()
        self.assertEqual(self.client.get(f'/api/animations/{key}').status_code, 200)
        self.assertEqual(self.mutate('delete', f'/api/animations/{key}/comments/{comment_id}').status_code, 403)
        self.login('alice')
        self.assertEqual(self.mutate('delete', f'/api/animations/{key}/comments/{comment_id}').status_code, 204)

    def test_legacy_rows_fall_back_to_name_and_block_homonym_login(self):
        """Les lignes historiques se rattachent au nom ; la connexion d'un homonyme est refusée."""
        self.add_legacy('hist', status=2)
        self.assertEqual(self.client.get('/api/animations/hist').status_code, 200)
        self.assertEqual(self.client.get('/api/animations/hist/comments').json['items'][0]['auteur'], 'alice')
        self.login('bob')
        self.assertEqual(self.client.get('/api/animations/hist').status_code, 403)
        self.add_homonym()
        with self.assertLogs(self.app.logger, 'WARNING'):
            response = self.login_homonym(expected=403)
        self.assertIn('plusieurs comptes', response.json['error']['message'])
        self.assertNotIn('alice2', str(response.json))

    def test_attach_command_is_non_destructive_and_never_guesses(self):
        """La commande de rattachement est non destructive en simulation et n'attribue jamais une ligne au hasard."""
        self.add_legacy('hist', 'alice')
        self.add_legacy('orphan', 'inconnu')
        alice = self.account_id('alice')
        self.add_homonym()
        with self.db() as db:
            self.assertEqual(attach_legacy_authors(db)['ambigus'], ['alice'])
            result = attach_legacy_authors(db, apply=True)
            db.commit()
            self.assertEqual(result['rattaches'], {'animation': 0, 'commentaire': 0})
            self.assertEqual(result['sans_compte'], ['inconnu'])
            self.assertIsNone(db.get(Animation, 'hist').fk_auteur_id)
            db.delete(db.scalar(select(Utilisateur).where(Utilisateur.identifiant == 'alice2')))
            db.commit()
            simulation = attach_legacy_authors(db)
            self.assertEqual(simulation['rattaches'], {'animation': 1, 'commentaire': 1})
            self.assertIsNone(db.get(Animation, 'hist').fk_auteur_id)
            attach_legacy_authors(db, apply=True)
            db.commit()
            self.assertEqual(db.get(Animation, 'hist').fk_auteur_id, alice)
            self.assertIsNone(db.get(Animation, 'orphan').fk_auteur_id)
            self.assertEqual(attach_legacy_authors(db)['rattaches'], {'animation': 0, 'commentaire': 0})
        # Rattachées, les lignes ne dépendent plus du nom : un homonyme peut se connecter.
        self.add_homonym()
        self.login_homonym()
        self.assertEqual(self.client.get('/api/animations/hist').status_code, 403)
        self.login('alice')
        self.assertEqual(self.client.get('/api/animations/hist').status_code, 200)

    def test_directory_rename_keeps_rights(self):
        """Un changement de nom dans l'annuaire n'ôte plus l'accès : le compte, pas le nom, fait foi."""
        key = self.create_animation()['id']
        with patch('animmalle.api.auth.authenticate', return_value={'name': 'Alice Martin', 'groups': []}):
            self.login_with('alice', 'x')
        self.assertEqual(self.client.get(f'/api/animations/{key}').json['auteurs'], 'Alice Martin')
        with self.db() as db:
            self.assertEqual(db.get(Animation, key).auteurs, 'Alice Martin')

    def test_change_author_requires_an_existing_account(self):
        """Le changement d'auteur exige un compte existant désigné sans ambiguïté."""
        key = self.create_animation()['id']
        self.login('bob')
        bob = self.account_id('bob')
        self.login('admin')
        url = f'/api/animations/{key}/author'
        self.assertEqual(self.mutate('put', url, {'auteurs': 'Personne'}).status_code, 422)
        self.assertEqual(self.mutate('put', url, {}).status_code, 422)
        self.assertEqual(self.mutate('put', url, {'auteurs': 'bob', 'utilisateur_id': bob}).status_code, 422)
        self.assertEqual(self.mutate('put', url, {'utilisateur_id': 99999}).status_code, 422)
        self.assertEqual(self.mutate('put', url, {'utilisateur_id': bob}).json['auteurs'], 'bob')
        with self.db() as db:
            self.assertEqual(db.get(Animation, key).fk_auteur_id, bob)
        self.login('alice')
        self.assertEqual(self.client.get(f'/api/animations/{key}').status_code, 403)
        self.login('bob')
        self.assertEqual(self.client.get(f'/api/animations/{key}').status_code, 200)
        # Par le nom : exactement un compte.
        self.login('admin')
        self.assertEqual(self.mutate('put', url, {'auteurs': 'alice'}).json['auteurs'], 'alice')
        self.add_homonym()
        self.assertEqual(self.mutate('put', url, {'auteurs': 'alice'}).status_code, 422)

    def test_comment_notification_targets_the_author_account(self):
        """La notification d'un commentaire vise le compte de l'auteur de l'animation."""
        key = self.create_animation()['id']
        self.login('admin')
        self.mutate('post', f'/api/animations/{key}/validate')
        self.add_homonym()
        with self.db() as db:
            db.get(Utilisateur, self.account_id('alice')).email = 'alice@exemple.org'
            db.scalar(select(Utilisateur).where(Utilisateur.identifiant == 'alice2')).email = 'autre@exemple.org'
            db.commit()
        self.login_homonym()
        with patch('animmalle.notifications.animation_commented') as notify:
            self.assertEqual(
                self.mutate('post', f'/api/animations/{key}/comments', {'commentaire': 'Salut'}).status_code, 201
            )
        self.assertEqual(notify.call_args.args[0], ['alice@exemple.org'])

    def test_legacy_rows_are_attached_at_first_login(self):
        """Les lignes historiques sont rattachées au compte à sa première connexion."""
        self.add_legacy('hist', 'carole')
        self.add_legacy('orphan', 'inconnu')
        with patch('animmalle.api.auth.authenticate', return_value={'name': 'carole', 'groups': []}):
            self.login_with('carole', 'x', 200)
        with self.db() as db:
            carole = db.scalar(select(Utilisateur.id).where(Utilisateur.identifiant == 'carole'))
            self.assertEqual(db.get(Animation, 'hist').fk_auteur_id, carole)
            comment_author = db.scalars(select(Commentaire.fk_auteur_id).where(Commentaire.auteur == 'carole')).one()
            self.assertEqual(comment_author, carole)
            self.assertIsNone(db.get(Animation, 'orphan').fk_auteur_id)
