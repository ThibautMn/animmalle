"""Validation du rendu uniquement : aucun sudo, service, réseau ou base."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('deploy', Path(__file__).resolve().parents[1] / 'lib/deploy.py')
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)


class DeployTests(unittest.TestCase):
    """Rendu Nginx et systemd, sans sudo, service, réseau ni base."""
    def config(self):
        """Fournit une configuration de déploiement minimale (adresses distinctes, relais TLS amont). Sortie : dictionnaire modifiable par chaque test."""
        return {'public': {'frontend_url': 'https://app.example.org', 'api_url': 'https://api.example.org'},
                'nuxt': {'port': 3000}, 'gunicorn': {'bind': '127.0.0.1:8000'},
                'nginx': {'listen': '127.0.0.1:8080', 'upstream_tls': True},
                'backend': {'max_upload_mb': 64, 'secret_key': 'SECRET'}, 'postgresql': {'password': 'SECRET'}}

    def test_routing_and_headers_without_secrets(self):
        """Routage, en-têtes transmis et limitation de débit sont générés, sans aucun secret dans la sortie."""
        output = deploy.render(self.config(), root=Path('/srv/animmalle'), node='/usr/bin/node', user='app')
        nginx = output['animmalle.conf']
        self.assertIn('location /api/', nginx)
        self.assertIn('location / { return 404; }', nginx)
        self.assertIn('proxy_set_header X-Forwarded-Proto https;', nginx)
        self.assertIn('proxy_set_header X-Forwarded-For $remote_addr;', nginx)
        self.assertIn('127.0.0.1:3000', nginx)
        self.assertIn('limit_req_zone $binary_remote_addr zone=animmalle_auth', nginx)
        self.assertIn('location /api/auth/ {\n        limit_req zone=animmalle_auth', nginx)
        self.assertNotIn('SECRET', str(output))
        self.assertIn('NITRO_HOST=127.0.0.1', output['animmalle-frontend.service'])

    def test_rejects_public_upstream_and_injection(self):
        """Adresses d'écoute invalides et tentatives d'injection dans les URL sont refusées."""
        for value in ('0.0.0.0:8080', '127.0.0.1:8080;bad', '127.0.0.1:99999'):
            config = self.config()
            config['nginx']['listen'] = value
            with self.assertRaises(ValueError):
                deploy.render(config, node='/usr/bin/node', user='app')
        config = self.config()
        config['public']['api_url'] = 'https://api.example.org;evil'
        with self.assertRaises(ValueError):
            deploy.render(config, node='/usr/bin/node', user='app')

    def test_seed_banners_only_when_empty(self):
        """Les bannières initiales ne sont copiées que si le dossier cible est vide ou absent."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'installation/bannieres_initiales').mkdir(parents=True)
            (root / 'installation/bannieres_initiales/a.jpg').write_bytes(b'x')
            config = {'paths': {'banners': root / 'banners'}}
            self.assertTrue(deploy.seed_banners(config, root=root))
            self.assertTrue((root / 'banners/a.jpg').is_file())
            (root / 'banners/a.jpg').unlink()
            (root / 'banners/b.jpg').write_bytes(b'y')
            self.assertFalse(deploy.seed_banners(config, root=root))
            self.assertFalse((root / 'banners/a.jpg').exists())

    def test_direct_tls_requires_certificates(self):
        """Nginx terminant TLS exige les chemins de certificat."""
        config = self.config()
        config['nginx'] = {'listen': '0.0.0.0:443', 'upstream_tls': False}
        with self.assertRaises(ValueError):
            deploy.render(config, node='/usr/bin/node', user='app')
        config['nginx'].update(certificate='/etc/cert.pem', certificate_key='/etc/key.pem')
        output = deploy.render(config, node='/usr/bin/node', user='app')
        self.assertIn('listen 0.0.0.0:443 ssl;', output['animmalle.conf'])
        self.assertIn('X-Forwarded-Proto $scheme;', output['animmalle.conf'])

    def test_remote_upstream_requires_allowed_addresses(self):
        """Un relais amont distant exige une liste d'adresses valides, appliquée avec deny all."""
        config = self.config()
        config['nginx']['listen'] = '0.0.0.0:80'
        with self.assertRaises(ValueError):
            deploy.render(config, node='/usr/bin/node', user='app')
        config['nginx']['upstream_allow'] = ['not-an-ip']
        with self.assertRaises(ValueError):
            deploy.render(config, node='/usr/bin/node', user='app')
        config['nginx']['upstream_allow'] = ['192.0.2.10', '198.51.100.0/24']
        nginx = deploy.render(config, node='/usr/bin/node', user='app')['animmalle.conf']
        self.assertIn('listen 0.0.0.0:80;', nginx)
        self.assertIn('allow 192.0.2.10/32;', nginx)
        self.assertIn('allow 198.51.100.0/24;', nginx)
        self.assertIn('deny all;', nginx)
        # Boucle locale autorisée pour la vérification post-déploiement.
        self.assertIn('allow 127.0.0.1;', nginx)
        self.assertIn('proxy_set_header X-Forwarded-Proto https;', nginx)

    def test_security_headers(self):
        """Les en-têtes de sécurité (HSTS, CSP, cadres, cache) sont posés selon le schéma et l'hôte."""
        nginx = deploy.render(self.config(), node='/usr/bin/node', user='app')['animmalle.conf']
        self.assertEqual(nginx.count('server_tokens off;'), 2)
        self.assertIn('add_header X-Frame-Options DENY always;', nginx)
        self.assertIn('''add_header Content-Security-Policy "frame-ancestors 'none'" always;''', nginx)
        self.assertEqual(nginx.count('Strict-Transport-Security'), 5)  # /api/auth/, /api/, /_nuxt/, /oidc et /
        for header in ('X-Content-Type-Options nosniff', 'Permissions-Policy "camera=()', 'Cross-Origin-Opener-Policy same-origin',
                       'Referrer-Policy strict-origin-when-cross-origin', 'Referrer-Policy no-referrer', 'Cache-Control "no-cache"',
                       'Cache-Control "$animmalle_asset_cache"'):
            self.assertIn(header, nginx)
        # Cache long réservé aux réponses réussies : une erreur sur /_nuxt/ n'est jamais conservée.
        self.assertIn('map $status $animmalle_asset_cache {\n    default "no-store";', nginx)
        self.assertIn('200 "public, max-age=31536000, immutable";', nginx)
        # Mode par défaut : signalement seul, l'origine API configurée est autorisée en connexion.
        self.assertIn("add_header Content-Security-Policy-Report-Only \"default-src 'self'; script-src 'self';", nginx)
        self.assertIn("connect-src 'self' https://api.example.org;", nginx)
        self.assertIn("object-src 'none'", nginx)
        self.assertNotIn("script-src 'self' 'unsafe", nginx)
        config = self.config()
        config['public'] = {'frontend_url': 'http://app.example.org', 'api_url': 'http://app.example.org'}
        nginx = deploy.render(config, node='/usr/bin/node', user='app')['animmalle.conf']
        self.assertNotIn('Strict-Transport-Security', nginx)
        self.assertIn('X-Frame-Options SAMEORIGIN', nginx)  # l'aperçu PDF de l'API est encadré par le frontend

    def test_csp_enforce_hashes_and_taxhub(self):
        """Le mode enforce, les empreintes de scripts et l'absence d'origine TaxHub dans la CSP sont respectés ; valeurs invalides refusées."""
        config = self.config()
        digest = 'sha256-' + 'A' * 43 + '='
        config['nginx'].update({'csp_mode': 'enforce', 'csp_script_hashes': [digest]})
        config['taxhub'] = {'api_url': 'https://taxhub.example.org/api', 'media_hosts': ['media.example.org']}
        nginx = deploy.render(config, node='/usr/bin/node', user='app')['animmalle.conf']
        self.assertIn('add_header Content-Security-Policy "default-src', nginx)
        self.assertNotIn('Report-Only', nginx)
        self.assertIn(f"script-src 'self' '{digest}';", nginx)
        # Les médias TaxHub passent par l'API : aucune origine TaxHub dans la politique.
        self.assertIn("img-src 'self' blob: data: https://api.example.org;", nginx)
        self.assertNotIn('taxhub.example.org', nginx)
        self.assertNotIn('media.example.org', nginx)
        for bad in ({'csp_mode': 'off'}, {'csp_script_hashes': ["'unsafe-inline'"]}, {'csp_script_hashes': 'x'}):
            broken = self.config()
            broken['nginx'].update(bad)
            with self.assertRaises(ValueError):
                deploy.render(broken, node='/usr/bin/node', user='app')

    def test_csp_check_detects_inline_scripts_and_headers(self):
        """check_csp détecte les en-têtes absents et les scripts en ligne non déclarés."""
        html = '<script>window.__NUXT__={}</script><script type="importmap">{"imports":{}}</script><script type="application/json">[1]</script><script src="/a.js"></script>'
        hashes = deploy.inline_script_hashes(html)
        self.assertEqual(len(hashes), 2)
        headers = 'HTTP/1.1 200\r\nContent-Security-Policy-Report-Only: x\r\nX-Content-Type-Options: nosniff\r\nReferrer-Policy: a\r\nPermissions-Policy: b\r\n'
        config = self.config()
        errors, warnings = deploy.check_csp(config, html, headers)
        self.assertEqual((errors, len(warnings)), ([], 1))  # report-only : avertissement seul
        config['nginx'].update({'csp_mode': 'enforce'})
        errors, _ = deploy.check_csp(config, html, headers)
        self.assertEqual(len(errors), 2)  # en-tête enforce absent + empreintes manquantes
        config['nginx']['csp_script_hashes'] = hashes
        errors, _ = deploy.check_csp(config, html, headers.replace('-Report-Only', ''))
        self.assertEqual(errors, [])

    def test_served_hashes_are_added_without_duplicates(self):
        """Les empreintes des scripts de Nuxt sont ajoutées une seule fois et reprises dans Nginx."""
        html = '<script>window.__NUXT__={buildId:"a"}</script><script type="importmap">{"imports":{}}</script>'
        manual = 'sha256-' + 'A' * 43 + '='
        config = self.config()
        config['nginx'].update({'csp_mode': 'enforce', 'csp_script_hashes': [manual]})
        added = deploy.add_served_hashes(config, html)
        self.assertEqual(len(added), 2)
        self.assertEqual(config['nginx']['csp_script_hashes'], [manual] + added)
        self.assertEqual(deploy.add_served_hashes(config, html), [])
        nginx = deploy.render(config, node='/usr/bin/node', user='app')['animmalle.conf']
        self.assertTrue(all(f"'{h}'" in nginx for h in added))
        self.assertEqual(deploy.check_csp(config, html, 'x: y')[1], [])

    def test_local_upstream_has_no_access_filter(self):
        """Un relais local n'ajoute aucun filtre d'accès."""
        nginx = deploy.render(self.config(), node='/usr/bin/node', user='app')['animmalle.conf']
        self.assertNotIn('deny all', nginx)

    def test_same_host_single_server_block(self):
        """Même nom d'hôte pour frontend et API : un seul bloc serveur, /api/ avant /."""
        config = self.config()
        config['public']['api_url'] = config['public']['frontend_url']
        nginx = deploy.render(config, node='/usr/bin/node', user='app')['animmalle.conf']
        self.assertEqual(nginx.count('server {'), 1)
        self.assertLess(nginx.index('location /api/'), nginx.index('location / {'))
        self.assertIn('proxy_pass http://127.0.0.1:8000;', nginx)
        self.assertIn('proxy_pass http://127.0.0.1:3000;', nginx)


class DeployValidationTests(unittest.TestCase):
    """Refus des paramètres de déploiement invalides."""
    config = DeployTests.config
    def test_nginx_port_distinct_from_services(self):
        """Nginx ne peut pas écouter sur le port de Nuxt ou de Gunicorn."""
        config = self.config()
        config['nginx']['listen'] = '127.0.0.1:3000'
        with self.assertRaises(ValueError):
            deploy.render(config, node='/usr/bin/node', user='app')

    def test_upstream_tls_must_be_boolean(self):
        """nginx.upstream_tls doit être un booléen."""
        config = self.config()
        config['nginx']['upstream_tls'] = 'yes'
        with self.assertRaises(ValueError):
            deploy.render(config, node='/usr/bin/node', user='app')

    def test_node_path_comes_from_environment(self):
        """Le chemin de Node de l'unité systemd est celui fourni, pas celui du PATH."""
        unit = deploy.render(self.config(), root=Path('/srv/a'), node='/home/app/.nvm/versions/node/v24.15.0/bin/node',
                             user='app')['animmalle-frontend.service']
        self.assertIn('ExecStart=/home/app/.nvm/versions/node/v24.15.0/bin/node /srv/a/frontend', unit)
