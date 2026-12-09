"""Recherche générale, mots et statistiques."""

from datetime import datetime

from base import ApiTestCase


class RechercheApiTests(ApiTestCase):
    """Tests de la recherche et des statistiques de l'API."""

    def test_general_search_and_words(self):
        """Recherche générale : mots multiples (ET), onglets et extraits."""
        outil = self.mutate(
            'post',
            '/api/outils',
            {
                'nom': 'Cartes du castor',
                'fk_type_outil_id': 7,
                'difficulte_id': 8,
                'description': '<p>Un jeu de cartes</p>',
                'variante': '',
                'materiel': '',
            },
        ).json
        media = self.mutate(
            'post',
            '/api/media',
            {
                'nom': 'Photo de loutre',
                'fk_type_mat_id': 6,
                'thematiques': [5],
                'description': '<p>Le castor et la loutre au bord de l’eau</p>',
            },
        ).json
        data = self.animation_data()
        data.update(titre='Les rivières', description='<p>Découverte du milieu</p>')
        data['sequences'][0].update(
            titre='Intro',
            description='<p>Les enfants construisent un barrage pour le castor</p>',
            outils=[outil['id']],
            materiel=[media['id']],
        )
        response = self.mutate('post', '/api/animations', data)
        self.assertEqual(response.status_code, 201, response.json)
        item = response.json
        other = self.mutate('post', '/api/animations', {**self.animation_data(), 'titre': 'Autre'}).json
        # Tri explicite par nom (A→Z, Z→A) ; valeur inconnue refusée.

        def titles(**args):
            """Titres des animations renvoyées par la liste pour des paramètres de requête.

            Paramètres :
                **args : paramètres de requête.

            Retourne :
                la liste des titres.
            """
            return [row['titre'] for row in self.client.get('/api/animations', query_string=args).json['items']]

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
        self.assertTrue(
            all(
                'castor' in extract['text'].casefold() or 'loutre' in extract['text'].casefold()
                for extract in response.json['items'][0]['extraits']
            )
        )
        response = self.client.get('/api/search?q=castor&kind=outils')
        self.assertEqual([entry['id'] for entry in response.json['items']], [outil['id']])
        self.assertEqual(response.json['counts'], {'animations': 1, 'outils': 1, 'media': 1})
        self.assertEqual(response.json['items'][0]['debut'], 'Un jeu de cartes')
        self.assertEqual(response.json['items'][0]['extraits'], [])
        long = self.mutate(
            'post',
            '/api/outils',
            {
                'nom': 'Long',
                'fk_type_outil_id': 7,
                'difficulte_id': 8,
                'variante': '',
                'materiel': '',
                'description': ''.join(f'<p>ligne {n}</p>' for n in range(1, 7)) + '<p>le zorglub final</p>',
            },
        ).json
        response = self.client.get('/api/search?q=zorglub&kind=outils')
        self.assertEqual(response.json['items'][0]['debut'], 'ligne 1\nligne 2\nligne 3\nligne 4')
        self.assertEqual(
            [e['text'] for e in response.json['items'][0]['extraits']], ['ligne 5 ligne 6 le zorglub final']
        )
        self.mutate('delete', f'/api/outils/{long["id"]}')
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

    def test_search_stats_authors_errors(self):
        """Pertinence, statistiques, auteurs et erreurs de paramètres."""
        self.create_animation()
        response = self.client.get('/api/animations?tag=5&page_size=1')
        self.assertEqual(response.json['items'][0]['pertinence']['matched'], 1)
        self.assertEqual(response.json['items'][0]['duree_minutes'], 10)
        self.assertEqual((response.json['duree_min'], response.json['duree_max']), (10, 10))
        self.assertEqual(response.json['items'][0]['fk_duree_id'], 1)
        self.assertEqual(self.client.get('/api/animations?tag=999').json['total'], 0)
        for query, total in (
            ('duree_min=10&duree_max=10', 1),
            ('duree_min=5&duree_max=15', 1),
            ('duree_min=11', 0),
            ('duree_max=9', 0),
            ('duree_min=0', 1),
        ):
            self.assertEqual(self.client.get(f'/api/animations?{query}').json['total'], total, query)
        self.assertEqual(self.client.get('/api/animations?duree_min=x').status_code, 422)
        self.assertEqual(self.client.get('/api/animations?page_size=0').status_code, 422)
        # `statut` et `non_statut` : mêmes messages pour les mêmes entrées invalides.
        for name in ('statut', 'non_statut'):
            for value, message in (
                ('x', 'Entier requis.'),
                ('', 'Entier requis.'),
                ('0', 'Valeur hors limites.'),
                ('-1', 'Valeur hors limites.'),
                ('99', 'Valeur hors limites.'),
            ):
                response = self.client.get('/api/animations', query_string={name: value})
                self.assertEqual(
                    (response.status_code, response.json['error']['fields']), (422, {name: [message]}), (name, value)
                )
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

    def test_authors_and_users_do_not_leak(self):
        """Les listes d'auteurs et d'utilisateurs ne divulguent rien aux comptes non autorisés."""
        self.create_animation()
        self.login('bob')
        self.assertEqual(self.client.get('/api/authors?q=ali').json['items'], [])
        self.assertEqual(self.client.get('/api/users?q=al').status_code, 403)
        self.login('admin')
        self.assertEqual(self.client.get('/api/authors?q=ali').json['items'], ['alice'])
