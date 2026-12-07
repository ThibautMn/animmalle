"""Médias, outils de facilitateur et import TaxHub."""

import io
import json
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError
from zipfile import ZipFile

from base import ApiTestCase
from sqlalchemy import select

from animmalle.models import TaxonMedia, Thesaurus


class MediaOutilsTests(ApiTestCase):
    def test_material_file_search_delete_and_export(self):
        response = self.mutate(
            'post',
            '/api/media',
            content_type='multipart/form-data',
            data={'data': json.dumps(self.material_data()), 'file': (io.BytesIO(b'%PDF test'), '../../test.pdf')},
        )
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
        self.assertEqual(
            (neighbors['found'], neighbors['previous'], neighbors['next'], neighbors['total']), (True, None, None, 1)
        )
        self.assertFalse(self.client.get(f'/api/media/{key}/neighbors?q=%25zzz_').json['found'])
        self.assertEqual(self.mutate('delete', f'/api/media/{key}').status_code, 403)
        response = self.client.get(f'/api/media/{key}/download')
        with ZipFile(io.BytesIO(response.data)) as archive:
            self.assertTrue(any(name.endswith('.odt') for name in archive.namelist()))
            self.assertTrue(any(name.startswith('medias/') for name in archive.namelist()))
        self.login('admin')
        self.assertEqual(self.mutate('delete', f'/api/media/{key}').status_code, 204)
        self.assertTrue(list(Path(self.settings['paths']['uploads']).glob('*.pdf')))

    def test_outil_facilitateur_crud_and_separation(self):
        data = {
            'nom': 'Un outil',
            'fk_type_outil_id': 7,
            'difficulte_id': 8,
            'variante': '<p>v</p>',
            'materiel': '<p>m</p>',
        }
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

        medias = [
            {
                'id_media': 5,
                'titre': 'Salamandre',
                'auteur': 'A',
                'source': 'PNC',
                'id_type': 2,
                'media_url': 'https://taxhub.test/static/medias/92 Salamandre.jpg',
            }
        ]
        taxa = [
            {'cd_ref': 92, 'lb_nom': 'Salamandra salamandra', 'nom_vern': 'Salamandre', 'search_name': 'x'},
            {'cd_ref': 93, 'lb_nom': 'Sans media', 'nom_vern': None},
        ]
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
            self.assertEqual(
                [item['cd_ref'] for item in self.client.get('/api/taxhub/taxa?q=sala').json['items']], [92]
            )
            self.assertEqual(self.client.get('/api/taxhub/taxa?q=sa').json['items'], [])
            with self.db() as db:
                self.assertEqual(list(db.scalars(select(TaxonMedia.cd_ref))), [92])
            # Un taxon déjà enregistré n'est plus revérifié, même si TaxHub ne publie plus son média.
            medias.clear()
            taxhub._NO_MEDIA.clear()
            self.assertEqual(
                [item['cd_ref'] for item in self.client.get('/api/taxhub/taxa?q=sala').json['items']], [92]
            )
            medias.append(
                {
                    'id_media': 5,
                    'titre': 'Salamandre',
                    'auteur': 'A',
                    'source': 'PNC',
                    'id_type': 2,
                    'media_url': 'https://taxhub.test/static/medias/92 Salamandre.jpg',
                }
            )
            self.assertEqual(self.client.get('/api/taxhub/taxa/92/media').json['items'][0]['id_media'], 5)
            self.assertEqual(
                self.mutate(
                    'post', '/api/taxhub/import', {'cd_ref': 92, 'id_media': 6, 'fk_type_mat_id': 6}
                ).status_code,
                404,
            )
            self.assertEqual(self.mutate('post', '/api/taxhub/import', {'cd_ref': 92, 'id_media': 5}).status_code, 422)
            response = self.mutate('post', '/api/taxhub/import', {'cd_ref': 92, 'id_media': 5, 'fk_type_mat_id': 6})
            self.assertEqual(response.status_code, 201, response.json)
            self.assertEqual(response.json['nom'], 'Salamandre')
            self.assertEqual(response.json['extension'], 'jpg')

    def test_taxhub_search_uses_media_list(self):
        from animmalle import taxhub

        # Le taxon illustré arrive après de nombreux taxons trouvés par leur auteur (« Blainville ») : il doit
        # rester proposé, sans interroger TaxHub taxon par taxon.
        taxa = [
            {
                'cd_ref': 1000 + index,
                'lb_nom': f'Genre{index}',
                'nom_vern': None,
                'nom_valide': f'Genre{index} Blainville, 1816',
            }
            for index in range(300)
        ]
        taxa += [
            {'cd_ref': 60636, 'lb_nom': 'Meles meles', 'nom_vern': 'Blaireau européen, Blaireau'},
            {'cd_ref': 60637, 'lb_nom': 'Blaireautus', 'nom_vern': None},
            {'cd_ref': 1001, 'lb_nom': 'Blainvillea', 'nom_vern': None},
        ]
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

        items = [
            {'lb_nom': 'Zus', 'nom_vern': None},
            {'lb_nom': 'Vulpina sp', 'nom_vern': None},
            {'lb_nom': 'A', 'nom_vern': 'Laîche des renards'},
            {'lb_nom': 'B', 'nom_vern': 'Renard roux, Goupil'},
            {'lb_nom': 'C', 'nom_vern': "Vulpie queue-d'écureuil"},
            {'lb_nom': 'D', 'nom_vern': 'Vigne des Vulpins'},
            {'lb_nom': 'E', 'nom_vern': 'Vulpie queue-de-rat'},
        ]
        ranked = sorted(items, key=lambda item: taxhub._sort_key(item, 'vulp'))
        self.assertEqual([item['lb_nom'] for item in ranked], ['C', 'E', 'D', 'A', 'B', 'Vulpina sp', 'Zus'])

    def test_media_list_order_tags_sort_and_exclusions(self):
        """Fige l'ordre des médias : pertinence des tags puis nom, tri explicite, exclusions."""
        with self.db() as db:
            db.add_all(
                [
                    Thesaurus(id=301, label='Rivière', reference='ref.thematiques', code=''),
                    Thesaurus(id=302, label='Forêt', reference='ref.thematiques', code=''),
                ]
            )
            db.commit()
        for nom, tags in (
            ('Zeta', [301, 302]),
            ('Alpha', [301]),
            ('Beta', [302]),
            ('Gamma', []),
            ('Delta', [301, 302]),
        ):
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
        self.assertEqual(
            listed('tag=301&tag=302&tri=nom&ordre=desc'), [('Zeta', 2), ('Delta', 2), ('Beta', 1), ('Alpha', 1)]
        )
        self.assertEqual(listed('non_tag=301'), [('Beta', 0), ('Gamma', 0)])
        self.assertEqual(listed('tag=302&non_tag=301'), [('Beta', 1)])
        self.assertEqual(listed('tag=301&non_tag=301'), [])
        self.assertEqual(listed('non_type=6'), [])
        self.assertEqual(listed('type=6&tag=302'), [('Beta', 1), ('Delta', 1), ('Zeta', 1)])
        page = self.client.get('/api/media?tag=301&tag=302&page=2&page_size=2').json
        self.assertEqual((page['total'], [row['nom'] for row in page['items']]), (4, ['Alpha', 'Beta']))
        neighbors = self.client.get(
            f'/api/media/{self.client.get("/api/media?tag=301&tag=302").json["items"][1]["id"]}/neighbors?tag=301&tag=302'
        ).json
        self.assertEqual((neighbors['position'], neighbors['total']), (2, 4))
        self.assertIsInstance(neighbors['previous'], int)
        self.assertIsInstance(neighbors['next'], int)

    def test_taxhub_disabled_answers_503(self):
        self.client.application.extensions['settings']['taxhub'] = {'api_url': ''}
        self.login('alice')
        self.assertFalse(self.client.get('/api/files/config').json['taxhub_enabled'])
        for url in ('/api/taxhub/taxa?q=sala', '/api/taxhub/taxa/92', '/api/taxhub/taxa/92/media'):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 503, url)
        self.assertEqual(
            self.mutate('post', '/api/taxhub/import', {'cd_ref': 92, 'id_media': 5, 'fk_type_mat_id': 6}).status_code,
            503,
        )
        self.client.application.extensions['settings']['taxhub'] = {'api_url': 'https://t.test'}
        self.assertTrue(self.client.get('/api/files/config').json['taxhub_enabled'])
