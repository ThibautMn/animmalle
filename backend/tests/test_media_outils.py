"""Médias, outils de facilitateur et import TaxHub."""

import io
import json
import urllib.request
from pathlib import Path
from unittest.mock import MagicMock, patch
from zipfile import ZipFile

from base import ApiTestCase, sample
from PIL import Image

from animmalle.models import Thesaurus


class MediaOutilsTests(ApiTestCase):
    """Tests de la médiathèque, des outils facilitateurs et de l'import TaxHub."""

    def test_material_file_search_delete_and_export(self):
        """Fichier, recherche, suppression et export d'un média."""
        response = self.mutate(
            'post',
            '/api/media',
            content_type='multipart/form-data',
            data={
                'data': json.dumps(self.material_data()),
                'file': (io.BytesIO(sample('pdf', b'test')), '../../test.pdf'),
            },
        )
        self.assertEqual(response.status_code, 201, response.json)
        key = response.json['id']
        self.assertNotIn('url', response.json)
        response = self.client.get(f'/api/media/{key}/file')
        self.assertEqual(response.data, sample('pdf', b'test'))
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
        response = self.fetch(f'/api/media/{key}/download')
        with ZipFile(io.BytesIO(response.data)) as archive:
            self.assertTrue(any(name.endswith('.odt') for name in archive.namelist()))
            self.assertTrue(any(name.startswith('medias/') for name in archive.namelist()))
        self.login('admin')
        self.assertEqual(self.mutate('delete', f'/api/media/{key}').status_code, 204)
        self.assertTrue(list(Path(self.settings['paths']['uploads']).glob('*.pdf')))

    def test_outil_file_can_be_detached(self):
        """Le fichier d'un outil peut être retiré."""
        data = {'nom': 'Outil', 'fk_type_outil_id': 7, 'variante': '', 'materiel': '', 'fk_type_mat_outil_id': 6}
        response = self.mutate(
            'post',
            '/api/outils',
            content_type='multipart/form-data',
            data={'data': json.dumps(data), 'file': (io.BytesIO(sample('pdf', b'test')), 'notice.pdf')},
        )
        self.assertEqual(response.status_code, 201, response.json)
        key = response.json['id']
        self.assertTrue(response.json['has_file'])
        response = self.mutate('delete', f'/api/outils/{key}/file')
        self.assertEqual(response.status_code, 200, response.json)
        self.assertFalse(response.json['has_file'])
        self.assertIsNone(response.json['fk_type_mat_outil_id'])
        self.assertFalse(self.client.get(f'/api/outils/{key}').json['has_file'])

    def test_outil_facilitateur_crud_and_separation(self):
        """Création, lecture, modification et suppression d'un outil, distincts des médias."""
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
        response = self.fetch(f'/api/outils/{key}/download')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.mutate('delete', f'/api/outils/{key}').status_code, 403)
        self.login('admin')
        self.mutate('put', '/api/pages/briseglace', {'contenu': 'Page'})
        self.assertEqual(self.client.get('/api/pages/briseglace').json['documents'][0]['id'], key)
        self.assertEqual(self.mutate('put', f'/api/outils/{key}', {**data, 'nom': 'Renommé'}).json['nom'], 'Renommé')
        self.assertEqual(self.mutate('delete', f'/api/outils/{key}').status_code, 204)
        self.assertEqual(self.client.get(f'/api/outils/{key}').status_code, 404)

    def setUp(self):
        """Vide le cache de recherche TaxHub et autorise l'hôte de médias de test."""
        super().setUp()
        from animmalle import taxhub

        taxhub._search_cache.clear()
        self.client.application.extensions['settings']['taxhub']['media_hosts'] = ['taxhub.test']

    def test_taxhub_search_media_and_import(self):
        """Recherche TaxHub, liste des médias d'un taxon et import dans la médiathèque."""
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
        taxa = [{'cd_ref': 92, 'lb_nom': 'Salamandra salamandra', 'nom_vern': 'Salamandre', 'search_name': 'x'}]

        def fake(url, limit):
            """Simule `taxhub._get` : liste de taxons ou de médias selon l'adresse demandée.

            Paramètres :
                url : adresse de l'API TaxHub.
                limit : taille maximale (ignorée).

            Retourne :
                le JSON de la réponse (octets).
            """
            if 'allnamebylist' in url:
                self.assertIn('id_list=50003', url)
                self.assertIn('have_media=true', url)
                return json.dumps(taxa).encode()
            if 'bycdref/92' in url:
                return json.dumps(medias).encode()
            raise AssertionError(url)

        def fake_media(url, limit):
            """Simule `taxhub._fetch_media` : renvoie une petite image JPEG.

            Paramètres :
                url : adresse du média (vérifiée).
                limit : taille maximale (ignorée).

            Retourne :
                le couple (contenu JPEG, `image/jpeg`).
            """
            self.assertEqual(url, 'https://taxhub.test/static/medias/92%20Salamandre.jpg')
            buffer = io.BytesIO()
            Image.new('RGB', (4, 4)).save(buffer, 'JPEG')
            return buffer.getvalue(), 'image/jpeg'

        with patch.object(taxhub, '_get', fake), patch.object(taxhub, '_fetch_media', fake_media):
            self.assertEqual(
                [item['cd_ref'] for item in self.client.get('/api/taxhub/taxa?q=sala').json['items']], [92]
            )
            self.assertEqual(self.client.get('/api/taxhub/taxa?q=sa').json['items'], [])
            medias.clear()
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

    def test_taxhub_search_filters_authors_and_synonyms(self):
        """La recherche TaxHub écarte les taxons trouvés par l'auteur et regroupe les synonymes."""
        from animmalle import taxhub

        # Taxons trouvés par leur seul auteur (« Blainville ») écartés ; synonymes regroupés par cd_ref.
        taxa = [
            {'cd_ref': 1001, 'lb_nom': 'Genre', 'nom_vern': None, 'nom_valide': 'Genre Blainville, 1816'},
            {'cd_ref': 60636, 'lb_nom': 'Meles meles', 'nom_vern': 'Blaireau européen, Blaireau'},
            {'cd_ref': 60636, 'lb_nom': 'Blaireautus', 'nom_vern': None},
        ]
        calls = []

        def fake(url, limit):
            """Simule `taxhub._get` : enregistre l'appel et renvoie des taxons.

            Paramètres :
                url : adresse de l'API TaxHub.
                limit : taille maximale (ignorée).

            Retourne :
                le JSON des taxons (octets).
            """
            if 'bycdref' in url:
                return json.dumps([{'id_media': 1, 'media_url': 'https://taxhub.test/a.jpg'}]).encode()
            calls.append(url)
            self.assertIn(f'limit={taxhub.MAX_CANDIDATES}', url)
            return json.dumps(taxa).encode()

        with patch.object(taxhub, '_get', fake):
            items = self.client.get('/api/taxhub/taxa?q=blai').json['items']
        self.assertEqual([item['cd_ref'] for item in items], [60636])
        self.assertEqual(len(calls), 1)

    def test_taxhub_search_hides_taxa_without_importable_media(self):
        """Un taxon dont aucun média n'a un hôte autorisé n'est pas proposé."""
        from animmalle import taxhub

        taxa = [
            {'cd_ref': 1, 'lb_nom': 'Pipistrellus nathusii', 'nom_vern': 'Pipistrelle de Nathusius'},
            {'cd_ref': 2, 'lb_nom': 'Pipistrellus pipistrellus', 'nom_vern': 'Pipistrelle commune'},
        ]

        def fake(url, limit):
            """Simule `taxhub._get` : le taxon 1 n'a qu'un média sur un hôte non autorisé.

            Paramètres :
                url : adresse de l'API TaxHub.
                limit : taille maximale (ignorée).

            Retourne :
                le JSON de la réponse (octets).
            """
            if 'bycdref/1' in url:
                return json.dumps([{'id_media': 1, 'media_url': 'https://autre.example/a.jpg'}]).encode()
            if 'bycdref/2' in url:
                return json.dumps([{'id_media': 2, 'media_url': 'https://taxhub.test/b.jpg'}]).encode()
            return json.dumps(taxa).encode()

        with patch.object(taxhub, '_get', fake):
            items = self.client.get('/api/taxhub/taxa?q=pipi').json['items']
        self.assertEqual([item['cd_ref'] for item in items], [2])

    def test_taxhub_sort_by_vernacular_name(self):
        """Classement des taxons par nom vernaculaire."""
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
        """Liste des médias : ordre, thématiques, tri et exclusions."""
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
            """Interroge la liste des médias avec des paramètres de requête.

            Paramètres :
                path : chaîne de requête (sans le « ? »).

            Retourne :
                la liste des couples (nom, nombre de thématiques trouvées).
            """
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
        """TaxHub désactivé : les routes répondent 503."""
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


class TaxhubSecurityTest(ApiTestCase):
    """Tests de sécurité du client TaxHub (hôtes, adresses privées, redirections, types de contenu)."""

    def setUp(self):
        """Prépare une configuration TaxHub de test et vide le cache de recherche."""
        super().setUp()
        from animmalle import taxhub

        taxhub._search_cache.clear()
        self.taxhub = taxhub
        self.cfg = self.client.application.extensions['settings']['taxhub']
        self.cfg.update(api_url='https://api.taxhub.test/api', media_hosts=['medias.test'], allow_private_network=False)
        self.login('admin')

    def run_in_app(self, function):
        """Exécute une fonction dans un contexte de requête.

        Paramètres :
            function : fonction sans argument.

        Retourne :
            le résultat de la fonction.
        """
        with self.client.application.test_request_context():
            return function()

    def rows(self, url):
        """Liste TaxHub d'un média pour une adresse donnée.

        Paramètres :
            url : adresse du média.

        Retourne :
            une liste d'un élément {id_media, titre, id_type, media_url}.
        """
        return [{'id_media': 5, 'titre': 'T', 'id_type': 2, 'media_url': url}]

    def media_ids(self, url):
        """Identifiants des médias acceptés par l'API pour une adresse de média.

        Paramètres :
            url : adresse du média renvoyée par TaxHub.

        Retourne :
            la liste des identifiants de médias conservés.
        """
        with patch.object(self.taxhub, '_get', lambda *_: json.dumps(self.rows(url)).encode()):
            return [m['id_media'] for m in self.client.get('/api/taxhub/taxa/92/media').json['items']]

    def test_media_host_whitelist(self):
        """Seuls les hôtes de la liste blanche sont acceptés pour les médias."""
        self.assertEqual(self.media_ids('https://medias.test/a.jpg'), [5])
        self.assertEqual(self.media_ids('https://api.taxhub.test/a.jpg'), [5])
        self.assertEqual(self.media_ids('http://127.0.0.1/a.jpg'), [])
        self.assertEqual(self.media_ids('https://autre.test/a.jpg'), [])
        self.assertEqual(self.media_ids('https://medias.test@evil.test/a.jpg'), [])
        self.assertEqual(self.media_ids('ftp://medias.test/a.jpg'), [])

    def test_import_from_other_host_is_refused(self):
        """L'import depuis un autre hôte est refusé."""
        with patch.object(self.taxhub, '_get', lambda *_: json.dumps(self.rows('https://autre.test/a.jpg')).encode()):
            response = self.mutate('post', '/api/taxhub/import', {'cd_ref': 92, 'id_media': 5, 'fk_type_mat_id': 6})
        self.assertEqual(response.status_code, 404)

    def test_private_addresses_are_refused_after_resolution(self):
        """Les adresses privées, après résolution du nom, sont refusées."""
        for address in ('127.0.0.1', '10.0.0.5', '169.254.169.254', '::1', 'fe80::1'):
            with patch.object(self.taxhub, '_addresses', lambda host, a=address: {a}):
                with self.assertRaises(Exception) as caught:
                    self.run_in_app(lambda: self.taxhub._fetch_media('https://medias.test/a.jpg', 1000))
                self.assertEqual(caught.exception.code, 422)
        with patch.object(self.taxhub, '_addresses', lambda host: {'93.184.216.34', '10.0.0.5'}):
            with self.assertRaises(Exception) as caught:  # noqa: B017 (HTTPException de Werkzeug)
                self.run_in_app(lambda: self.taxhub._fetch_media('https://medias.test/a.jpg', 1000))
            self.assertEqual(caught.exception.code, 422)

    def test_private_network_can_be_allowed(self):
        """Le réseau privé peut être autorisé par la configuration."""
        self.cfg['allow_private_network'] = True
        with (
            patch.object(self.taxhub, '_addresses', lambda host: {'10.0.0.5'}),
            patch.object(self.taxhub, '_read', lambda url, limit, media=False: (b'ok', 'image/jpeg')),
        ):
            self.assertEqual(
                self.run_in_app(lambda: self.taxhub._fetch_media('https://medias.test/a.jpg', 10)),
                (b'ok', 'image/jpeg'),
            )

    def test_redirects_are_never_followed(self):
        """Les redirections ne sont jamais suivies."""
        handler = next(h for h in self.taxhub._opener.handlers if isinstance(h, self.taxhub._NoRedirect))
        self.assertIsNone(handler.redirect_request(None, None, 302, 'Found', {}, 'http://127.0.0.1/'))
        self.assertFalse(any(type(h) is urllib.request.HTTPRedirectHandler for h in self.taxhub._opener.handlers))

    def test_media_redirects_are_followed_with_checks(self):
        """Les redirections d'un média sont suivies, chaque destination étant contrôlée."""
        self.cfg['media_hosts'] = ['medias.test', 'cdn.test']
        steps = {
            'https://medias.test/a': self.taxhub._Redirect('https://cdn.test/b'),
            'https://cdn.test/b': (b'ok', 'image/jpeg'),
        }

        def read(url, limit, media=False):
            """Simule `_read` : redirection ou contenu selon l'adresse."""
            step = steps[url]
            if isinstance(step, Exception):
                raise step
            return step

        with (
            patch.object(self.taxhub, '_addresses', lambda host: {'93.184.216.34'}),
            patch.object(self.taxhub, '_read', read),
        ):
            self.assertEqual(
                self.run_in_app(lambda: self.taxhub._fetch_media('https://medias.test/a', 10)), (b'ok', 'image/jpeg')
            )
            # Destination hors liste blanche : refusée.
            steps['https://medias.test/a'] = self.taxhub._Redirect('https://evil.test/b')
            with self.assertRaises(Exception) as caught:  # noqa: B017 (HTTPException de Werkzeug)
                self.run_in_app(lambda: self.taxhub._fetch_media('https://medias.test/a', 10))
            self.assertEqual(caught.exception.code, 422)
            # Boucle de redirections : refusée.
            steps['https://medias.test/a'] = self.taxhub._Redirect('https://medias.test/a')
            with self.assertRaises(Exception) as caught:  # noqa: B017
                self.run_in_app(lambda: self.taxhub._fetch_media('https://medias.test/a', 10))
            self.assertEqual(caught.exception.code, 422)

    def test_media_credits_are_plain_text(self):
        """Les crédits TaxHub contenant du HTML sont ramenés à du texte."""
        text = self.taxhub._text
        self.assertEqual(
            text('<a rel="nofollow" class="external text" href="http://x.de">Andreas Trepte</a>'), 'Andreas Trepte'
        )
        self.assertEqual(text('A &amp; B <b>C</b>'), 'A & B C')
        self.assertEqual(text(None), '')

    def test_generic_ogg_type_is_read_as_audio(self):
        """Le type générique application/ogg (Wikimedia) est traité comme de l'audio."""
        response = MagicMock()
        response.headers.get_content_type.return_value = 'application/ogg'
        response.read.return_value = b'x'
        response.__enter__.return_value = response
        with patch.object(self.taxhub._opener, 'open', return_value=response):
            read = self.run_in_app(lambda: self.taxhub._read('https://medias.test/a.ogg', 10, True))
        self.assertEqual(read, (b'x', 'audio/ogg'))

    def test_content_type_is_checked(self):
        """Le type de contenu des médias est vérifié."""
        for content_type, status in (('image/jpeg', None), ('application/pdf', None), ('text/html', 422)):
            response = MagicMock()
            response.headers.get_content_type.return_value = content_type
            response.read.return_value = b'x'
            response.__enter__.return_value = response
            with patch.object(self.taxhub._opener, 'open', return_value=response):
                if status is None:
                    read = self.run_in_app(lambda: self.taxhub._read('https://medias.test/a', 10, True))
                    self.assertEqual(read, (b'x', content_type))
                else:
                    with self.assertRaises(Exception) as caught:
                        self.run_in_app(lambda: self.taxhub._read('https://medias.test/a', 10, True))
                    self.assertEqual(caught.exception.code, status)

    def test_preview_is_relayed_with_safe_types(self):
        """L'aperçu est relayé uniquement pour des types sûrs."""
        rows = self.rows('https://medias.test/a.bin')
        for kind, status in (('image/jpeg', 200), ('application/pdf', 200), ('image/svg+xml', 422), ('audio/ogg', 200)):
            with (
                patch.object(self.taxhub, '_get', lambda *_: json.dumps(rows).encode()),
                patch.object(self.taxhub, '_fetch_media', lambda url, limit, k=kind: (b'data', k)),
            ):
                response = self.client.get('/api/taxhub/taxa/92/media/5/preview')
            self.assertEqual(response.status_code, status, kind)
            if status == 200:
                self.assertEqual(response.headers['Content-Type'], kind)
                self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')
                self.assertEqual(response.data, b'data')
        with patch.object(self.taxhub, '_get', lambda *_: json.dumps(rows).encode()):
            self.assertEqual(self.client.get('/api/taxhub/taxa/92/media/6/preview').status_code, 404)
            self.assertEqual(self.client.get('/api/taxhub/taxa/92/media/x/preview').status_code, 404)

    def test_search_is_cached_and_throttled(self):
        """La recherche est mise en cache et limitée par compte."""
        calls = []

        def fake(url, limit):
            """Simule `taxhub._get` : enregistre l'adresse appelée.

            Paramètres :
                url : adresse de l'API TaxHub.
                limit : taille maximale (ignorée).

            Retourne :
                une liste JSON vide (octets).
            """
            calls.append(url)
            return b'[]'

        self.client.application.extensions['settings']['backend']['heavy_requests_per_minute'] = 3
        with patch.object(self.taxhub, '_get', fake):
            for _ in range(5):
                self.assertEqual(self.client.get('/api/taxhub/taxa?q=sala').status_code, 200)
            self.assertEqual(len(calls), 1)
            self.assertEqual(self.client.get('/api/taxhub/taxa?q=loup').status_code, 200)
            self.assertEqual(self.client.get('/api/taxhub/taxa?q=lynx').status_code, 200)
            response = self.client.get('/api/taxhub/taxa?q=blaireau')
        self.assertEqual(response.status_code, 429)
        self.assertIn('Retry-After', response.headers)

    def test_config_validation(self):
        """La validation de la section `taxhub` refuse les valeurs invalides."""
        from animmalle import config

        for bad in ({'media_hosts': 'x'}, {'media_hosts': ['a/b']}, {'allow_private_network': 'oui'}):
            with self.assertRaises(ValueError):
                config._validate_taxhub({'taxhub': {'api_url': 'https://t.test', **bad}})
        data = {'taxhub': {'api_url': 'https://t.test', 'media_hosts': ['Medias.Test']}}
        config._validate_taxhub(data)
        self.assertEqual(data['taxhub']['media_hosts'], ['medias.test'])
