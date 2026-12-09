"""Animations, séquences, commentaires et voisinage."""

import copy

from base import ApiTestCase
from sqlalchemy import func, select

from animmalle.models import Sequence, Thesaurus


class AnimationsTests(ApiTestCase):
    """Tests de l'API des animations : cycle de vie, séquences, droits et navigation."""

    def test_animation_lifecycle_permissions_and_comments(self):
        """Création, droits de lecture et de modification, validation, commentaires et suppression d'une animation."""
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
        self.assertEqual(self.mutate('delete', f'/api/animations/{key}/comments/{comment.json["id"]}').status_code, 403)
        self.login('alice')
        self.assertEqual(self.mutate('delete', f'/api/animations/{key}/comments/{comment.json["id"]}').status_code, 204)
        self.assertEqual(self.mutate('delete', f'/api/animations/{key}').status_code, 403)
        self.login('admin')
        self.assertEqual(self.mutate('delete', f'/api/animations/{key}').status_code, 204)
        with self.db() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Sequence)), 0)

    def test_sequences_update_reorder_remove_and_rollback(self):
        """Mise à jour, réordonnancement et suppression des séquences, avec annulation en cas d'erreur."""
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
        """Liste des séquences : filtres, visibilité selon les droits et copie dans une autre animation."""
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
        copy_data['sequences'] = [
            {key: value for key, value in result['items'][1].items() if key not in ('id', 'animation')}
        ]
        copy_data['sequences'][0]['titre'] = 'Copie modifiée'
        created = self.mutate('post', '/api/animations', copy_data)
        self.assertEqual(created.status_code, 201, created.json)
        self.assertNotIn(created.json['sequences'][0]['id'], [s['id'] for s in result['items']])
        self.assertEqual(
            self.client.get(f'/api/animations/{other["id"]}').json['sequences'][0]['titre'], 'Jeu du castor'
        )
        self.assertEqual(self.client.get('/api/sequences').json['total'], 3)
        # Une copie non modifiée n'apparaît pas une seconde fois dans la liste.
        same = self.animation_data()
        same['sequences'] = [
            {key: value for key, value in result['items'][1].items() if key not in ('id', 'animation')}
        ]
        self.assertEqual(self.mutate('post', '/api/animations', same).status_code, 201)
        self.assertEqual(self.client.get('/api/sequences').json['total'], 3)
        # Les séquences d'animations privées restent invisibles aux autres utilisateurs.
        self.login('bob')
        self.assertEqual(self.client.get('/api/sequences').json['total'], 0)

    def test_foreign_sequence_and_validation_refused(self):
        """Refus d'une séquence appartenant à une autre animation et de la validation par un non-administrateur."""
        first, second = self.create_animation(), self.create_animation()
        data = self.animation_data()
        data['sequences'][0]['id'] = first['sequences'][0]['id']
        self.assertEqual(self.mutate('put', f'/api/animations/{second["id"]}', data).status_code, 422)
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

    def test_animation_neighbors(self):
        """Animations précédente et suivante dans la liste triée."""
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
