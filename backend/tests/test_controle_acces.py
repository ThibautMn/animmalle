"""Contrôle d'accès des écritures réservées : chaque appel d'administration du frontend est refusé (403) sans droit."""

from base import ApiTestCase

# (méthode, chemin) de toutes les écritures et lectures d'administration appelées par le frontend
# (`AdminUsers`, `AdminBanners`, `AdminThesaurus`, `PictoDialog`, `pages/[name].vue`).
ADMIN_ONLY = (
    ('get', '/api/accounts'),
    ('get', '/api/accounts/check-email?email=x@exemple.org'),
    ('post', '/api/accounts'),
    ('put', '/api/accounts/1'),
    ('put', '/api/accounts/1/role'),
    ('post', '/api/accounts/1/password-reset'),
    ('delete', '/api/accounts/1'),
    ('get', '/api/banners'),
    ('post', '/api/banners'),
    ('put', '/api/banners/inconnue.jpg'),
    ('delete', '/api/banners/inconnue.jpg'),
    ('put', '/api/pages/notice'),
)
THESAURUS_ONLY = (
    ('post', '/api/thesaurus'),
    ('put', '/api/thesaurus/5'),
    ('put', '/api/thesaurus/5/move'),
    ('delete', '/api/thesaurus/5'),
    ('put', '/api/thesaurus/5/pictogram'),
    ('delete', '/api/thesaurus/5/pictogram'),
)


class ControleAccesTests(ApiTestCase):
    """Tests du contrôle d'accès aux routes d'administration et du thésaurus."""

    def assert_all_forbidden(self, routes):
        """Vérifie que chaque route est interdite (403) à l'utilisateur connecté.

        Paramètres :
            routes : couples (méthode, chemin) à tester.

        Retourne :
            rien.
        """
        for method, path in routes:
            self.assertEqual(self.mutate(method, path, {}).status_code, 403, f'{method} {path}')

    def test_animator_cannot_use_administration_routes(self):
        """Un animateur ne peut utiliser aucune route réservée."""
        self.login('alice')
        session = self.client.get('/api/auth/session').json
        self.assertEqual((session['is_admin'], session['can_edit_thesaurus']), (False, False))
        self.assert_all_forbidden(ADMIN_ONLY + THESAURUS_ONLY)

    def test_visitor_cannot_use_administration_routes(self):
        """Un visiteur ne peut utiliser aucune route réservée."""
        self.login('admin')
        self.external_account(role='visiteur')
        self.login_with('ext@exemple.org', 'mot-de-passe-solide')
        self.assert_all_forbidden(ADMIN_ONLY + THESAURUS_ONLY)

    def test_anonymous_session_cannot_use_administration_routes(self):
        """Une session anonyme ne peut utiliser aucune route réservée."""
        self.token = self.client.get('/api/auth/session').json['csrf_token']
        for method, path in ADMIN_ONLY + THESAURUS_ONLY:
            self.assertIn(self.mutate(method, path, {}).status_code, (401, 403), f'{method} {path}')

    def test_role_not_taken_from_the_request(self):
        """Un utilisateur simple ne gagne aucun droit en l'affirmant dans l'en-tête ou le corps."""
        self.login('alice')
        response = self.client.put(
            '/api/pages/notice',
            json={'contenu': 'x', 'is_admin': True, 'role': 'administrateur'},
            headers={'X-CSRF-Token': self.token, 'X-Role': 'administrateur'},
        )
        self.assertEqual(response.status_code, 403)
