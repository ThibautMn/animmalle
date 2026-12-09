"""Durcissement OpenID Connect : HTTPS, endpoints vérifiés, claim de login, id_token, cache de découverte."""

import base64
import json
import time
from unittest import mock

from base import ApiTestCase

from animmalle import config, oidc

ISSUER = 'https://idp.test'
DISCOVERY = ISSUER + '/.well-known/openid-configuration'


def document(**changes):
    """Document de découverte OpenID de test.

    Paramètres :
        **changes : champs qui remplacent ceux par défaut.

    Retourne :
        le dictionnaire du document.
    """
    base = {
        'issuer': ISSUER,
        'authorization_endpoint': ISSUER + '/authorize',
        'token_endpoint': ISSUER + '/token',
        'userinfo_endpoint': ISSUER + '/userinfo',
    }
    return {**base, **changes}


def cfg(**changes):
    """Configuration OpenID de test.

    Paramètres :
        **changes : valeurs qui remplacent celles par défaut.

    Retourne :
        le dictionnaire de configuration.
    """
    return {
        'discovery_url': DISCOVERY,
        'client_id': 'cid',
        'allow_http': False,
        'endpoint_origins': [],
        'login_claim': 'preferred_username',
        **changes,
    }


def id_token(**claims):
    """Id_token de test (signature factice).

    Paramètres :
        **claims : claims qui remplacent ceux par défaut.

    Retourne :
        le jeton (texte).
    """
    body = {'iss': ISSUER, 'aud': 'cid', 'exp': time.time() + 60, 'sub': 's1', **claims}
    payload = base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip('=')
    return f'x.{payload}.y'


class ConfigTests(ApiTestCase):
    """Tests de la validation de la configuration OpenID."""

    def validate(self, **oidc_cfg):
        """Valide une configuration OpenID de test.

        Paramètres :
            **oidc_cfg : champs de `auth.oidc` qui remplacent ceux par défaut.

        Retourne :
            la section `oidc` complétée.
        """
        auth = {
            'mode': 'local',
            'oidc': {'discovery_url': DISCOVERY, 'client_id': 'c', 'client_secret': 'secret-oidc-test', **oidc_cfg},
        }
        config.validate_oidc(auth, {'frontend_url': 'https://front.test'})
        return auth['oidc']

    def test_http_discovery_refused(self):
        """Une adresse de découverte en http est refusée."""
        with self.assertRaises(ValueError):
            self.validate(discovery_url='http://idp.test/.well-known/openid-configuration')
        with self.assertRaises(ValueError):
            self.validate(discovery_url='http://idp.test/x', allow_http=True)

    def test_http_localhost_allowed_for_development(self):
        """http://localhost est permis avec `allow_http`."""
        result = self.validate(discovery_url='http://localhost:8080/realm', allow_http=True)
        self.assertTrue(result['allow_http'])

    def test_defaults_and_invalid_values(self):
        """Valeurs par défaut et valeurs invalides."""
        result = self.validate()
        self.assertEqual(
            (result['login_claim'], result['allow_http'], result['endpoint_origins']), ('preferred_username', False, [])
        )
        for bad in (
            {'allow_http': 'oui'},
            {'endpoint_origins': 'x'},
            {'endpoint_origins': ['http://a.test']},
            {'issuer': 'http://idp.test'},
            {'login_claim': 'a\nb'},
        ):
            with self.assertRaises(ValueError, msg=bad):
                self.validate(**bad)
        self.assertEqual(
            self.validate(endpoint_origins=['https://auth.test'])['endpoint_origins'], ['https://auth.test']
        )


class DiscoveryTests(ApiTestCase):
    """Tests du document de découverte OpenID."""

    def test_valid_document(self):
        """Un document valide est accepté."""
        self.assertEqual(oidc.check_discovery(document(), cfg())['token_endpoint'], ISSUER + '/token')

    def test_endpoint_on_another_origin_refused(self):
        """Un point d'accès d'une autre origine est refusé."""
        with self.assertRaises(ValueError):
            oidc.check_discovery(document(token_endpoint='https://evil.test/token'), cfg())
        extra = cfg(endpoint_origins=['https://auth.test'])
        oidc.check_discovery(document(token_endpoint='https://auth.test/token'), extra)

    def test_insecure_or_missing_endpoint_refused(self):
        """Un point d'accès non sécurisé ou absent est refusé."""
        for bad in (
            {'userinfo_endpoint': 'http://idp.test/userinfo'},
            {'token_endpoint': None},
            {'authorization_endpoint': 'ftp://idp.test/a'},
        ):
            with self.assertRaises(ValueError, msg=bad):
                oidc.check_discovery(document(**bad), cfg())

    def test_issuer_must_match(self):
        """L'émetteur doit correspondre à celui attendu."""
        with self.assertRaises(ValueError):
            oidc.check_discovery(document(issuer='https://autre.test'), cfg())
        oidc.check_discovery(document(issuer=ISSUER + '/'), cfg())

    def test_declared_issuer_replaces_derived_one(self):
        """L'émetteur déclaré remplace celui déduit de l'adresse."""
        declared = cfg(discovery_url=ISSUER + '/index.php' + oidc.WELL_KNOWN, issuer=ISSUER)
        oidc.check_discovery(document(), declared)
        with self.assertRaises(ValueError):
            oidc.check_discovery(document(), cfg(discovery_url=ISSUER + '/index.php' + oidc.WELL_KNOWN))
        with self.assertRaises(ValueError):
            oidc.check_discovery(document(issuer='https://autre.test'), declared)

    def test_http_localhost_only_with_flag(self):
        """http://localhost n'est accepté qu'avec l'option de développement."""
        local = 'http://localhost:8080'
        doc = {k: f'{local}/{k}' for k in oidc.ENDPOINTS} | {'issuer': local}
        settings = cfg(discovery_url=local + oidc.WELL_KNOWN, allow_http=True)
        oidc.check_discovery(doc, settings)
        with self.assertRaises(ValueError):
            oidc.check_discovery(doc, {**settings, 'allow_http': False})

    def test_cache_expires(self):
        """Le cache de découverte expire."""
        self.enable_oidc()
        oidc._discovery.clear()
        with self.client.application.test_request_context():
            with mock.patch('animmalle.oidc._http_json', return_value=document()) as fetch:
                oidc.discovery()
                oidc.discovery()
                self.assertEqual(fetch.call_count, 1)
                with mock.patch(
                    'animmalle.oidc.time.monotonic', return_value=time.monotonic() + oidc.DISCOVERY_TTL + 1
                ):
                    oidc.discovery()
                self.assertEqual(fetch.call_count, 2)

    def test_foreign_endpoint_gives_503(self):
        """Un point d'accès étranger donne un 503."""
        self.enable_oidc()
        oidc._discovery.clear()
        bad = document(token_endpoint='https://evil.test/token')
        with mock.patch('animmalle.oidc._http_json', return_value=bad):
            response = self.client.get('/api/auth/oidc/authorize?state=abcdefgh&code_challenge=' + 'a' * 43)
        self.assertEqual(response.status_code, 503)

    def test_invalid_json_gives_503(self):
        """Un JSON invalide donne un 503."""
        self.enable_oidc()
        oidc._discovery.clear()
        with mock.patch('animmalle.oidc._http_json', side_effect=json.JSONDecodeError('x', 'y', 0)):
            response = self.client.get('/api/auth/oidc/authorize?state=abcdefgh&code_challenge=' + 'a' * 43)
        self.assertEqual(response.status_code, 503)


class IdTokenTests(ApiTestCase):
    """Tests du contrôle de l'id_token."""

    def test_valid(self):
        """Un id_token valide est accepté."""
        oidc.check_id_token(id_token(), cfg(), {'sub': 's1'})
        oidc.check_id_token(id_token(aud=['autre', 'cid']), cfg(), {})

    def test_refused(self):
        """Les id_token incohérents ou expirés sont refusés."""
        for token in (
            id_token(iss='https://evil.test'),
            id_token(aud='autre'),
            id_token(exp=time.time() - 5),
            id_token(sub='s2'),
            'pas-un-jeton',
        ):
            with self.assertRaises(oidc.InvalidOidcAuth, msg=token):
                oidc.check_id_token(token, cfg(), {'sub': 's1'})

    def test_exchange_validates_id_token(self):
        """L'échange du code valide l'id_token."""
        self.enable_oidc()
        oidc._discovery.clear()
        oidc._discovery[self.client.application.extensions['settings']['auth']['oidc']['discovery_url']] = (
            time.monotonic(),
            document(),
        )

        def run(token):
            """Échange un code avec des réponses simulées et un id_token donné.

            Paramètres :
                token : id_token renvoyé par le fournisseur simulé.

            Retourne :
                les claims userinfo.
            """
            answers = [{'access_token': 'a', 'id_token': token}, {'sub': 's1', 'preferred_username': 'admin'}]
            with (
                self.client.application.test_request_context(),
                mock.patch('animmalle.oidc._http_json', side_effect=answers),
            ):
                return oidc.exchange_code('c', 'v' * 43)

        self.assertEqual(run(id_token())['preferred_username'], 'admin')
        with self.assertRaises(oidc.InvalidOidcAuth):
            run(id_token(aud='autre'))


class LoginClaimTests(ApiTestCase):
    """Tests de la lecture du login dans les claims."""

    def test_configured_claim_used_without_fallback(self):
        """Seul le claim configuré est utilisé, sans repli."""
        with self.client.application.test_request_context():
            self.client.application.extensions['settings']['auth']['oidc'] = cfg(login_claim='sub')
            self.assertEqual(oidc.login_from_claims({'sub': ' u1 ', 'preferred_username': 'admin'}), 'u1')
            self.client.application.extensions['settings']['auth']['oidc'] = cfg()
            self.assertEqual(oidc.login_from_claims({'sub': 'u1'}), '')
            self.assertEqual(oidc.login_from_claims({'preferred_username': 7}), '')
