"""Thésaurus et pictogrammes."""

import io

from base import ApiTestCase


class ThesaurusTests(ApiTestCase):
    """Tests de l'API du thésaurus et des pictogrammes."""

    def test_thesaurus_reserved_to_thesaurus_groups(self):
        """La modification du thésaurus est réservée aux groupes autorisés."""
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
        """Doublons, références invalides et suppression des termes."""
        self.assertEqual(
            self.mutate('post', '/api/thesaurus', {'label': 'Tag', 'reference': 'ref.thematiques'}).status_code, 403
        )
        self.login('admin')
        data = {'label': 'Tag', 'reference': 'ref.thematiques'}
        created = self.mutate('post', '/api/thesaurus', data)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(self.mutate('post', '/api/thesaurus', data).status_code, 409)
        self.assertEqual(self.mutate('delete', '/api/thesaurus/105').status_code, 409)
        self.assertEqual(self.mutate('delete', f'/api/thesaurus/{created.json["id"]}').status_code, 204)
        self.create_animation()
        self.assertEqual(self.mutate('delete', '/api/thesaurus/1').status_code, 409)

    def test_thesaurus_tool_type_code_generated(self):
        """Le code d'un type d'outil est généré à partir de son libellé."""
        self.login('admin')

        def create(label, reference='ref.type_outil'):
            """Crée un terme par l'API.

            Paramètres :
                label : libellé du terme.
                reference : catégorie du terme.

            Retourne :
                le code généré.
            """
            response = self.mutate('post', '/api/thesaurus', {'label': label, 'reference': reference})
            self.assertEqual(response.status_code, 201, response.json)
            return response.json['code']

        self.assertEqual(create('Débats & échanges'), 'debats_echanges')
        self.assertEqual(create('Debats, echanges'), 'debats_echanges_2')
        self.assertEqual(create('???'), 'type_outil')
        self.assertEqual(create('Forêt', 'ref.thematiques'), '')

    def test_thesaurus_move_changes_display_order(self):
        """Le déplacement d'un terme change l'ordre d'affichage."""
        self.login('admin')
        first = self.mutate('post', '/api/thesaurus', {'label': 'B', 'reference': 'ref.thematiques'}).json
        second = self.mutate('post', '/api/thesaurus', {'label': 'A', 'reference': 'ref.thematiques'}).json
        self.assertEqual(second['position'], first['position'] + 1)

        def order():
            """Ordre d'affichage des termes « A » et « B » de la catégorie des thématiques.

            Retourne :
                la liste des libellés dans l'ordre de l'API.
            """
            items = self.client.get('/api/thesaurus?reference=ref.thematiques').json['items']
            return [item['label'] for item in items if item['label'] in ('A', 'B')]

        self.assertEqual(order(), ['B', 'A'])
        self.assertEqual(
            self.mutate('put', f'/api/thesaurus/{second["id"]}/move', {'direction': 'up'}).status_code, 200
        )
        self.assertEqual(order(), ['A', 'B'])
        self.assertEqual(
            self.mutate('put', f'/api/thesaurus/{second["id"]}/move', {'direction': 'up'}).status_code, 200
        )
        self.assertEqual(order(), ['A', 'B'])
        self.assertEqual(self.mutate('put', f'/api/thesaurus/{second["id"]}/move', {'direction': 'x'}).status_code, 422)

    def test_pictogram_upload_replace_rename_delete(self):
        """Envoi, remplacement, renommage et suppression d'un pictogramme."""
        png = b'\x89PNG\r\n\x1a\n' + b'0' * 20

        def send(data, name='a.png'):
            """Envoie un pictogramme pour le terme 5.

            Paramètres :
                data : contenu du fichier (octets).
                name : nom du fichier.

            Retourne :
                la réponse de l'API.
            """
            return self.mutate(
                'put',
                '/api/thesaurus/5/pictogram',
                content_type='multipart/form-data',
                data={'file': (io.BytesIO(data), name)},
            )

        self.assertEqual(send(png).status_code, 403)
        self.login('admin')
        item = next(i for i in self.client.get('/api/thesaurus').json['items'] if i['id'] == 5)
        self.assertEqual(item['reference'], 'ref.thematiques')
        self.assertEqual(self.fetch('/api/thesaurus/5/pictogram').status_code, 404)
        self.assertEqual(send(b'pas un png').status_code, 422)
        self.assertEqual(send(png).status_code, 204)
        self.assertEqual(self.fetch('/api/thesaurus/5/pictogram').data, png)
        self.assertEqual(send(png + b'1').status_code, 204)
        self.assertEqual(self.fetch('/api/thesaurus/5/pictogram').data, png + b'1')
        self.assertEqual(self.mutate('put', '/api/thesaurus/5', {'label': 'Nouveau nom'}).status_code, 200)
        self.assertEqual(self.fetch('/api/thesaurus/5/pictogram').data, png + b'1')
        self.assertEqual(self.mutate('delete', '/api/thesaurus/5/pictogram').status_code, 204)
        self.assertEqual(self.mutate('delete', '/api/thesaurus/5/pictogram').status_code, 404)
        self.assertEqual(send(png).status_code, 204)
        self.assertEqual(self.mutate('put', '/api/thesaurus/5', {'label': 'a/b'}).status_code, 422)
        self.assertEqual(send(png).status_code, 204)
        self.assertEqual(
            self.mutate(
                'put',
                '/api/thesaurus/1/pictogram',
                content_type='multipart/form-data',
                data={'file': (io.BytesIO(png), 'a.png')},
            ).status_code,
            204,
        )

    def test_pictogram_kept_when_database_refuses_change(self):
        """Renommage vers un libellé pris ou suppression d'un terme référencé : le PNG reste en place."""
        png = b'\x89PNG\r\n\x1a\n' + b'0' * 20
        self.login('admin')
        self.assertEqual(
            self.mutate(
                'put',
                '/api/thesaurus/5/pictogram',
                content_type='multipart/form-data',
                data={'file': (io.BytesIO(png), 'a.png')},
            ).status_code,
            204,
        )
        label = next(i for i in self.client.get('/api/thesaurus').json['items'] if i['id'] == 5)['label']
        other = next(i for i in self.client.get('/api/thesaurus').json['items'] if i['id'] == 6)['label']
        self.assertEqual(self.mutate('put', '/api/thesaurus/5', {'label': other}).status_code, 409)
        self.assertEqual(self.fetch('/api/thesaurus/5/pictogram').data, png)
        category = next(i for i in self.client.get('/api/thesaurus').json['items'] if i['code'] == 'ref.thematiques')
        self.assertEqual(
            self.mutate(
                'put',
                f'/api/thesaurus/{category["id"]}/pictogram',
                content_type='multipart/form-data',
                data={'file': (io.BytesIO(png), 'a.png')},
            ).status_code,
            204,
        )
        self.assertEqual(self.mutate('delete', f'/api/thesaurus/{category["id"]}').status_code, 409)
        self.assertEqual(self.fetch(f'/api/thesaurus/{category["id"]}/pictogram').data, png)
        self.assertEqual(
            label, next(i for i in self.client.get('/api/thesaurus').json['items'] if i['id'] == 5)['label']
        )

    def test_thesaurus_update_label(self):
        """Renommage d'un terme."""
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

    def test_thesaurus_label_cannot_hit_system_images_or_break_paths(self):
        """Un libellé ne peut ni viser une image système ni sortir du dossier."""
        self.login('admin')
        for label in ('favicon', 'FAVICON', 'user_logo', '.caché', 'a/b', 'a\\b', 'nul\x00', 'tab\t'):
            response = self.mutate('post', '/api/thesaurus', {'label': label, 'reference': 'ref.thematiques'})
            self.assertEqual(response.status_code, 422, label)
        created = self.mutate('post', '/api/thesaurus', {'label': 'Libre', 'reference': 'ref.thematiques'})
        self.assertEqual(created.status_code, 201)
        renamed = self.mutate('put', f'/api/thesaurus/{created.json["id"]}', {'label': 'favicon'})
        self.assertEqual(renamed.status_code, 422)
