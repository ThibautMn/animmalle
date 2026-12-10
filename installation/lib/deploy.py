"""Prépare les unités et le proxy ; applique uniquement sur demande explicite."""
import base64
import getpass
import hashlib
import ipaddress
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
NGINX = Path('/usr/sbin/nginx')
NGINX_SITE = Path('/etc/nginx/conf.d/animmalle.conf')
SERVICES = ('animmalle-backend', 'animmalle-frontend')


# Zone de limitation de débit des routes d'authentification (contexte http : conf.d est inclus dans http).
# $binary_remote_addr est l'adresse du pair direct : derrière un proxy amont, c'est celle du proxy ; le seuil est donc
# volontairement large, la limitation fine par login et par IP cliente étant faite par le backend.
RATE_LIMIT_ZONE = 'limit_req_zone $binary_remote_addr zone=animmalle_auth:10m rate=60r/m;\n\n'

# Cache des fichiers de /_nuxt/ selon le code de réponse : une erreur (404 après une reconstruction sans redémarrage,
# 502) ne doit jamais être conservée un an par le navigateur ou le relais amont.
ASSET_CACHE_MAP = ('map $status $animmalle_asset_cache {\n'
                   '    default "no-store";\n'
                   '    200 "public, max-age=31536000, immutable";\n'
                   '    206 "public, max-age=31536000, immutable";\n'
                   '    304 "public, max-age=31536000, immutable";\n'
                   '}\n\n')


def origins(config):
    """Valide les adresses publiques du frontend et de l'API.

    Paramètre : config, configuration complète (section public : frontend_url et api_url).
    Sortie : tuple (frontend, api) de résultats urlsplit ; lève ValueError si une adresse n'est pas une origine
    http(s)://nom sans port, chemin ni paramètre, ou si les deux schémas diffèrent.
    """
    front = urlsplit(config['public']['frontend_url'])
    api = urlsplit(config['public']['api_url'])
    for url in (front, api):
        if url.scheme not in ('http', 'https') or not url.hostname or not re.fullmatch(r'[a-zA-Z0-9.-]+', url.netloc) or url.path not in ('', '/') or url.query or url.fragment:
            raise ValueError('public.frontend_url et public.api_url : origines http(s)://nom sans port, chemin ni paramètre.')
    if front.scheme != api.scheme:
        raise ValueError('public.frontend_url et public.api_url doivent utiliser le même schéma HTTP(S).')
    return front, api


def nginx_listen(config):
    """Valide l'adresse d'écoute de Nginx.

    Paramètre : config, configuration complète (nginx.listen, « 127.0.0.1:8080 » par défaut).
    Sortie : la chaîne « adresse:port » ; lève ValueError si l'adresse n'est pas 127.0.0.1 ou 0.0.0.0 ou si le
    port sort de 1 à 65535.
    """
    cfg = config['nginx']
    listen = cfg.get('listen', '127.0.0.1:8080')
    if not isinstance(listen, str) or not re.fullmatch(r'(?:127\.0\.0\.1|0\.0\.0\.0):[0-9]{1,5}', listen) or not 1 <= int(listen.rsplit(':', 1)[1]) <= 65535:
        raise ValueError('nginx.listen invalide : 127.0.0.1:PORT ou 0.0.0.0:PORT.')
    return listen


PERMISSIONS_POLICY = 'camera=(), microphone=(), geolocation=(), payment=()'


def content_security_policy(config, front, api, same_host):
    """Construit la politique CSP (Content-Security-Policy) des pages du frontend.

    Les origines viennent exclusivement de la configuration validée.
    Paramètres : config, configuration complète (nginx.csp_mode et nginx.csp_script_hashes) ; front et api,
    adresses publiques (résultats urlsplit) ; same_host, vrai si frontend et API partagent le même nom DNS
    (non utilisé actuellement dans la construction de la politique).
    Sortie : tuple (nom de l'en-tête, valeur) ; le nom est Content-Security-Policy en mode enforce,
    Content-Security-Policy-Report-Only en mode report-only. Lève ValueError si le mode ou les empreintes sont invalides.
    """
    cfg = config['nginx']
    hashes = cfg.get('csp_script_hashes', [])
    if not isinstance(hashes, list) or not all(isinstance(h, str) and re.fullmatch(r'sha256-[A-Za-z0-9+/]{43}=', h) for h in hashes):
        raise ValueError('nginx.csp_script_hashes doit être une liste d’empreintes sha256-… (44 caractères base64).')
    api_origin = f'{api.scheme}://{api.hostname}'
    scripts = ' '.join(["'self'"] + [f"'{h}'" for h in hashes])
    sources = lambda *extra: ' '.join(dict.fromkeys(extra))
    policy = [
        "default-src 'self'",
        f'script-src {scripts}',
        "style-src 'self' 'unsafe-inline'",
        'img-src ' + sources("'self'", 'blob:', 'data:', api_origin),
        'media-src ' + sources("'self'", 'blob:', api_origin),
        'frame-src ' + sources("'self'", 'blob:', api_origin),
        'connect-src ' + sources("'self'", api_origin),
        "font-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
    ]
    mode = cfg.get('csp_mode', 'report-only')
    if mode not in ('report-only', 'enforce'):
        raise ValueError('nginx.csp_mode doit valoir report-only ou enforce.')
    name = 'Content-Security-Policy' if mode == 'enforce' else 'Content-Security-Policy-Report-Only'
    return name, '; '.join(policy)


def render(config, root=ROOT, node=None, user=None):
    """Produit, sans rien écrire ni appliquer, la configuration Nginx et les unités systemd.

    Valide au passage ports, adresses, TLS, relais amont et caractères des chemins.
    Paramètres : config, configuration complète (public, nginx, nuxt, gunicorn, backend) ; root, racine du dépôt ;
    node, chemin de l'exécutable Node (celui du PATH par défaut) ; user, compte du service (compte courant par défaut).
    Sortie : dictionnaire nom de fichier -> contenu (animmalle.conf, animmalle-backend.service,
    animmalle-frontend.service) ; lève ValueError si un paramètre est invalide ou si Node est introuvable.
    """
    node = node or shutil.which('node')
    user = user or getpass.getuser()
    if not node:
        raise ValueError('Node est requis (phase node).')
    # Ces chemins sont incorporés dans des directives systemd, sans shell.
    for value in (str(root), node, user):
        if not re.fullmatch(r'[a-zA-Z0-9_./@-]+', value):
            raise ValueError('Chemin du dépôt, de Node ou compte de service : caractères non pris en charge (espaces, accents…).')
    front, api = origins(config)
    # Même nom DNS pour le frontend et l'API : un seul bloc serveur, /api/ vers Gunicorn, le reste vers Nuxt.
    same_host = front.hostname == api.hostname
    cfg = config['nginx']
    upstream_tls = cfg.get('upstream_tls', False)
    if type(upstream_tls) is not bool:
        raise ValueError('nginx.upstream_tls doit valoir true ou false.')
    listen = nginx_listen(config)
    allow = cfg.get('upstream_allow', [])
    if upstream_tls and not listen.startswith('127.0.0.1:'):
        # Proxy TLS amont sur une autre machine : adresses autorisées obligatoires, tout le reste est refusé.
        if not isinstance(allow, list) or not allow:
            raise ValueError('Un relais TLS amont distant exige nginx.upstream_allow (adresses ou réseaux autorisés).')
        try:
            allow = [str(ipaddress.ip_network(str(a), strict=False)) for a in allow]
        except ValueError:
            raise ValueError('nginx.upstream_allow invalide.') from None
        # La boucle locale reste autorisée pour la vérification post-déploiement.
        allow = ['127.0.0.1'] + [a for a in allow if a != '127.0.0.1/32']
    else:
        allow = []
    access = ''.join(f'\n    allow {a};' for a in allow) + ('\n    deny all;' if allow else '')
    nuxt = config['nuxt']
    port = nuxt.get('port')
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError('nuxt.port doit être compris entre 1024 et 65535.')
    bind = config['gunicorn']['bind']
    if not isinstance(bind, str) or not re.fullmatch(r'127\.0\.0\.1:[0-9]{1,5}', bind):
        raise ValueError('gunicorn.bind doit être 127.0.0.1:PORT pour ce déploiement.')
    if int(bind.split(':')[1]) == port:
        raise ValueError('Gunicorn et Nuxt doivent utiliser des ports distincts.')
    if int(listen.rsplit(':', 1)[1]) in (port, int(bind.split(':')[1])):
        raise ValueError('nginx.listen doit utiliser un port distinct de Gunicorn et de Nuxt.')
    blocks = []
    nuxt_target = f'127.0.0.1:{port}'
    if same_host:
        servers = [(front, [('/api/', bind), ('/_nuxt/', nuxt_target), ('= /oidc', nuxt_target), ('/', nuxt_target)])]
    else:
        servers = [(front, [('/_nuxt/', nuxt_target), ('= /oidc', nuxt_target), ('/', nuxt_target)]), (api, [('/api/', bind), ('/', None)])]
    for url, locations in servers:
        tls = ''
        if url.scheme == 'https' and not upstream_tls:
            for key in ('certificate', 'certificate_key'):
                if not re.fullmatch(r'/[a-zA-Z0-9_./-]+', cfg.get(key) or ''):
                    raise ValueError('nginx.certificate et nginx.certificate_key requis lorsque Nginx termine TLS.')
            tls = f"\n    ssl_certificate {cfg['certificate']};\n    ssl_certificate_key {cfg['certificate_key']};\n    ssl_protocols TLSv1.2 TLSv1.3;"
        listen_line = listen + (' ssl' if tls else '')
        # L'origine publique est validée ; on écrase les en-têtes fournis par le client.
        scheme = url.scheme if upstream_tls else '$scheme'
        parts = []
        # add_header d'un bloc location masque ceux du serveur : HSTS est donc répété avec les en-têtes anti-cadre.
        hsts = '\n        add_header Strict-Transport-Security "max-age=31536000" always;' if url.scheme == 'https' else ''
        frame = 'SAMEORIGIN' if same_host else 'DENY'
        ancestors = "'self'" if same_host else "'none'"
        for location, target in locations:
            if target is None:  # nom API distinct : seul /api/ est servi
                parts.append(f'    location {location} {{ return 404; }}')
                continue
            proxy = f'''        proxy_pass http://{target};
        proxy_http_version 1.1;
        proxy_set_header Host {url.hostname};
        proxy_set_header X-Forwarded-Host {url.hostname};
        proxy_set_header X-Forwarded-Proto {scheme};
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Port {443 if url.scheme == 'https' else 80};
        proxy_set_header Connection "";
        proxy_read_timeout 90s;'''
            if location == '/api/':
                # Première barrière contre la force brute, en amont du limiteur applicatif (par login et par IP).
                parts.append(f'    location /api/auth/ {{\n        limit_req zone=animmalle_auth burst=10 nodelay;\n        limit_req_status 429;\n{proxy}{hsts}\n    }}')
            # Pages du frontend : jamais encadrées (sauf par elles-mêmes) ; l'API pose ses propres en-têtes.
            # add_header d'un bloc location masque ceux du serveur : chaque location frontend porte donc tout le jeu.
            if target and location != '/api/':
                csp_name, csp = content_security_policy(config, front, api, same_host)
                referrer = 'no-referrer' if location == '= /oidc' else 'strict-origin-when-cross-origin'
                # Seuls les fichiers de /_nuxt/ portent une empreinte dans leur nom : eux seuls sont mis en cache longtemps.
                cache = '$animmalle_asset_cache' if location == '/_nuxt/' else 'no-cache'
                anti_frame = (f'\n        proxy_hide_header Cache-Control;'
                              f'\n        add_header Cache-Control "{cache}" always;'
                              f'\n        add_header X-Frame-Options {frame} always;'
                              f'\n        add_header Content-Security-Policy "frame-ancestors {ancestors}" always;'
                              f'\n        add_header {csp_name} "{csp}" always;'
                              f'\n        add_header X-Content-Type-Options nosniff always;'
                              f'\n        add_header Referrer-Policy {referrer} always;'
                              f'\n        add_header Permissions-Policy "{PERMISSIONS_POLICY}" always;'
                              f'\n        add_header Cross-Origin-Opener-Policy same-origin always;{hsts}')
            else:
                anti_frame = hsts
            parts.append(f'    location {location} {{\n{proxy}{anti_frame}\n    }}')
        header = f'''server {{
    listen {listen_line};
    server_name {url.hostname};
    server_tokens off;{tls}{access}
    client_max_body_size {config['backend']['max_upload_mb']}m;
'''
        blocks.append(header + '\n'.join(parts) + '\n}')

    def unit(description, working, command, environment=''):
        """Génère le texte d'une unité systemd durcie.

        Paramètres : description, libellé de l'unité ; working, sous-dossier du dépôt servant de répertoire de travail ;
        command, ligne ExecStart ; environment, lignes « Environment=… » facultatives.
        Sortie : contenu de l'unité (chaîne).
        """
        return f'''[Unit]
Description={description}
After=network.target

[Service]
Type=simple
User={user}
WorkingDirectory={root}/{working}
ExecStart={command}
{environment}Restart=on-failure
RestartSec=5
UMask=0077
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
'''
    return {
        'animmalle.conf': RATE_LIMIT_ZONE + ASSET_CACHE_MAP + '\n\n'.join(blocks) + '\n',
        'animmalle-backend.service': unit('AnimMalle API', '', f'{root}/.venv/bin/gunicorn -c {root}/backend/gunicorn.conf.py'),
        'animmalle-frontend.service': unit('AnimMalle Nuxt', 'frontend', f'{node} {root}/frontend/.output/server/index.mjs', f'Environment=NITRO_HOST=127.0.0.1\nEnvironment=NITRO_PORT={port}\n'),
    }


def command(*args, show_output=False):
    """Exécute une commande système et lève une erreur nommant l'étape en échec (les arguments ne contiennent aucun secret).

    Paramètres : args, programme et ses arguments ; show_output, si vrai, joint la sortie de la commande au message d'erreur.
    Sortie : la sortie (standard et erreur mêlées) de la commande ; lève RuntimeError si le code de retour est non nul.
    """
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if result.returncode:
        detail = f'\n{result.stdout.strip()}' if show_output and result.stdout.strip() else ''
        raise RuntimeError(f'Échec de « {" ".join(args)} ».{detail}')
    return result.stdout


def http_status(url, resolve=None, insecure=False):
    """Interroge une adresse HTTP avec curl et renvoie le code de statut.

    Paramètres : url, adresse à appeler ; resolve, association « hôte:port:adresse » imposée à curl (facultatif) ;
    insecure, si vrai, n'impose pas la validité du certificat TLS (vérification locale d'un certificat de production).
    Sortie : code HTTP (entier), ou 0 si la requête échoue.
    """
    args = ['curl', '-sS', '-o', '/dev/null', '-w', '%{http_code}', '--max-time', '10']
    if resolve:
        args += ['--resolve', resolve]
    if insecure:
        args.append('-k')
    result = subprocess.run(args + [url], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    return int(result.stdout) if result.stdout.isdigit() else 0


def fetch(url, resolve=None, insecure=False, headers_only=False):
    """Récupère le corps ou les en-têtes d'une réponse HTTP avec curl.

    Paramètres : url, adresse à appeler ; resolve et insecure, comme pour http_status ;
    headers_only, si vrai, renvoie les en-têtes au lieu du corps.
    Sortie : le texte demandé, ou une chaîne vide en cas d'échec.
    """
    args = ['curl', '-sS', '--max-time', '10']
    args += ['-D', '-', '-o', '/dev/null'] if headers_only else []
    if resolve:
        args += ['--resolve', resolve]
    if insecure:
        args.append('-k')
    result = subprocess.run(args + [url], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    return result.stdout if result.returncode == 0 else ''


def inline_script_hashes(html):
    """Calcule les empreintes CSP des scripts en ligne exécutables (les blocs de données JSON ne sont pas soumis à la CSP).

    Paramètre : html, texte d'une page HTML.
    Sortie : liste d'empreintes « sha256-… » (base64), dans l'ordre d'apparition, doublons compris.
    """
    found = []
    for attributes, body in re.findall(r'<script([^>]*)>(.*?)</script>', html, re.S):
        if 'src=' in attributes or 'application/json' in attributes or not body.strip():
            continue
        found.append('sha256-' + base64.b64encode(hashlib.sha256(body.encode()).digest()).decode())
    return found


def add_served_hashes(config, html):
    """Ajoute à la CSP les empreintes des scripts en ligne servis par Nuxt (build du dépôt, donc de confiance).

    Ils varient à chaque build (nom du fichier d'entrée dans l'importmap, identifiant de build) : une liste
    saisie à la main serait périmée au build suivant.

    Paramètres : config, configuration complète, modifiée sur place (nginx.csp_script_hashes) ; html, page servie par Nuxt.
    Sortie : liste des empreintes nouvellement ajoutées (vide si tout était déjà déclaré).
    """
    cfg = config['nginx']
    declared = list(cfg.get('csp_script_hashes') or [])
    added = [h for h in dict.fromkeys(inline_script_hashes(html)) if h not in declared]
    cfg['csp_script_hashes'] = declared + added
    return added


def check_csp(config, html, headers):
    """Contrôle les en-têtes de sécurité réellement servis et les empreintes des scripts en ligne.

    Paramètres : config, configuration complète (nginx.csp_mode, nginx.csp_script_hashes) ; html, page servie par Nuxt ;
    headers, en-têtes de la réponse de Nginx (texte brut).
    Sortie : tuple (erreurs, avertissements), deux listes de phrases ; une empreinte manquante est une erreur
    en mode enforce et un simple avertissement en report-only.
    """
    cfg = config['nginx']
    mode = cfg.get('csp_mode', 'report-only')
    name = 'content-security-policy' if mode == 'enforce' else 'content-security-policy-report-only'
    names = {line.split(':', 1)[0].strip().lower() for line in headers.splitlines() if ':' in line}
    errors, warnings = [], []
    for header in (name, 'x-content-type-options', 'referrer-policy', 'permissions-policy'):
        if header not in names:
            errors.append(f'en-tête {header} absent de la réponse Nginx')
    declared = set(cfg.get('csp_script_hashes') or [])
    missing = [h for h in dict.fromkeys(inline_script_hashes(html)) if h not in declared]
    if missing:
        message = ('scripts en ligne de Nuxt non déclarés dans nginx.csp_script_hashes : ' + ', '.join(missing))
        # Bloquant en enforce (l'application ne démarrerait pas) ; simple avertissement en report-only.
        (errors if mode == 'enforce' else warnings).append(message)
    return errors, warnings


def wait_for(description, check, timeout=60):
    """Attend qu'une condition soit remplie, en la testant toutes les 2 secondes.

    Paramètres : description, libellé affiché ; check, fonction sans argument renvoyant une valeur vraie quand
    la condition est remplie ; timeout, durée maximale d'attente en secondes.
    Sortie : aucune valeur (affiche « OK ») ; lève RuntimeError si le délai est dépassé.
    """
    deadline = time.monotonic() + timeout
    while True:
        status = check()
        if status:
            print(f'  OK  {description}')
            return
        if time.monotonic() > deadline:
            raise RuntimeError(f'{description} : aucune réponse correcte après {timeout} s.')
        time.sleep(2)


def verify(config):
    """Vérifie réellement les services, le routage Nginx et les en-têtes de sécurité après déploiement.

    Paramètre : config, configuration complète (gunicorn.bind, nuxt.port, public, nginx).
    Sortie : aucune valeur (affiche chaque contrôle réussi) ; lève RuntimeError si un service ne démarre pas,
    si une adresse ne répond pas correctement ou si la politique CSP est incohérente.
    """
    print('Vérification du déploiement :')
    for service in SERVICES:
        def active(service=service):
            """Indique si l'unité systemd du service est active (booléen)."""
            return subprocess.run(['systemctl', 'is-active', '--quiet', service]).returncode == 0
        try:
            wait_for(f'service {service} actif', active, timeout=30)
        except RuntimeError:
            raise RuntimeError(f'Le service {service} ne démarre pas : consulter « sudo journalctl -u {service} -n 50 --no-pager ».') from None
    bind = config['gunicorn']['bind']
    port = config['nuxt']['port']
    wait_for(f'API Gunicorn http://{bind}/api/health', lambda: http_status(f'http://{bind}/api/health') == 200)
    wait_for(f'Nuxt http://127.0.0.1:{port}/', lambda: 200 <= http_status(f'http://127.0.0.1:{port}/') < 400)
    front, api = origins(config)
    listen_port = int(nginx_listen(config).rsplit(':', 1)[1])
    direct_tls = front.scheme == 'https' and not config['nginx'].get('upstream_tls', False)
    scheme = 'https' if direct_tls else 'http'
    for url, path in ((api, '/api/health'), (front, '/')):
        target = f'{scheme}://{url.hostname}:{listen_port}{path}'
        resolve = f'{url.hostname}:{listen_port}:127.0.0.1'
        expected = (lambda s: s == 200) if path == '/api/health' else (lambda s: 200 <= s < 400)
        wait_for(f'Nginx {url.hostname}{path} (via 127.0.0.1:{listen_port})',
                 lambda: expected(http_status(target, resolve, insecure=direct_tls)), timeout=20)
    html = fetch(f'http://127.0.0.1:{port}/')
    headers = fetch(f'{scheme}://{front.hostname}:{listen_port}/', f'{front.hostname}:{listen_port}:127.0.0.1', insecure=direct_tls, headers_only=True)
    errors, warnings = check_csp(config, html, headers)
    for warning in warnings:
        print(f'  Attention : {warning}')
    if errors:
        raise RuntimeError('Politique CSP : ' + ' ; '.join(errors) + '.')
    print(f'  OK  en-têtes de sécurité et CSP ({config["nginx"].get("csp_mode", "report-only")})')


def warn_default_site(config):
    """Avertit si le site Nginx « default » reste actif alors que Nginx écoute sur toutes les interfaces.

    Paramètre : config, configuration complète (nginx.listen).
    Sortie : aucune valeur ; affiche un avertissement le cas échéant.
    """
    listen = nginx_listen(config)
    default = Path('/etc/nginx/sites-enabled/default')
    if listen.startswith('0.0.0.0:') and default.exists():
        print('Attention : le site Nginx « default » est actif. Une requête dont Host ne correspond pas aux noms '
              'publics y aboutira. Le désactiver si besoin : sudo unlink /etc/nginx/sites-enabled/default')


def install_units(target):
    """Copie les unités systemd générées dans /etc/systemd/system (sudo), en gardant une copie « .previous » des anciennes.

    Paramètre : target, dossier (Path) contenant les fichiers .service générés.
    Sortie : aucune valeur ; lève RuntimeError si une copie échoue.
    """
    for name in (f'{s}.service' for s in SERVICES):
        destination = Path('/etc/systemd/system') / name
        if destination.exists():
            command('sudo', 'cp', '-p', str(destination), str(destination) + '.previous')
        command('sudo', 'install', '-m', '644', str(target / name), str(destination))


def install_nginx(target):
    """Installe la configuration Nginx générée : sauvegarde l'existante, la remplace puis la valide (nginx -t).

    Si la validation échoue, la configuration précédente est restaurée (ou le fichier supprimé s'il est nouveau).
    Paramètre : target, dossier (Path) contenant animmalle.conf.
    Sortie : aucune valeur ; lève RuntimeError si nginx -t échoue (la restauration est faite avant l'erreur).
    """
    backup = NGINX_SITE.with_name(NGINX_SITE.name + '.previous')
    existed = NGINX_SITE.exists()
    if existed:
        command('sudo', 'cp', '-p', str(NGINX_SITE), str(backup))
    command('sudo', 'install', '-m', '644', str(target / 'animmalle.conf'), str(NGINX_SITE))
    try:
        command('sudo', str(NGINX), '-t', show_output=True)
    except RuntimeError:
        if existed:
            command('sudo', 'cp', '-p', str(backup), str(NGINX_SITE))
        else:
            command('sudo', 'rm', '-f', str(NGINX_SITE))
        raise


def seed_banners(config, root=ROOT):
    """Copie le jeu initial de bannières vers paths.banners, seulement si ce dossier est absent ou vide.

    Paramètres : config, configuration complète (paths.banners, Path) ; root, racine du dépôt.
    Sortie : True si la copie a eu lieu, False sinon ; lève ValueError si paths.banners existe sans être un dossier.
    """
    source = root / 'installation/bannieres_initiales'
    target = config['paths']['banners']
    if os.path.lexists(target) and not target.is_dir():
        raise ValueError(f'{target} existe mais n\'est pas un dossier (fichier ou lien cassé) : le déplacer ou corriger paths.banners.')
    if not source.is_dir() or (target.is_dir() and any(target.iterdir())):
        return False
    shutil.copytree(source, target, dirs_exist_ok=True)
    return True


def main():
    """Point d'entrée : prépare ou applique le déploiement selon l'argument de la ligne de commande.

    « prepare » écrit les fichiers dans installation/generated sans modifier le système ; « apply » installe Nginx et
    systemd, redémarre les services, ajoute les empreintes CSP de Nuxt puis vérifie le routage.
    Paramètre : aucun (lit sys.argv et la variable d'environnement ANIMMALLE_NODE).
    Sortie : aucune valeur ; lève ValueError ou RuntimeError si un prérequis manque ou si une étape échoue.
    """
    if sys.argv[1:] not in (['prepare'], ['apply']):
        raise ValueError('Utilisation : deploy.py prepare|apply')
    sys.path.insert(0, str(ROOT / 'backend'))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from animmalle.config import CONFIG_PATH
    from check import load_deploy_config

    config = load_deploy_config(CONFIG_PATH)
    # Le script Bash transmet le Node compatible retenu (nvm ou système) : jamais un Node arbitraire du PATH.
    if seed_banners(config):
        print('Bannières initiales copiées dans', config['paths']['banners'])
    content = render(config, node=os.environ.get('ANIMMALLE_NODE'))
    target = ROOT / 'installation/generated'
    target.mkdir(mode=0o700, exist_ok=True)
    for name, value in content.items():
        path = target / name
        path.write_text(value)
        path.chmod(0o600)
    if sys.argv[1] == 'prepare':
        print('Configurations préparées dans installation/generated ; aucune modification système.')
        return
    if not (ROOT / 'frontend/.output/server/index.mjs').is_file():
        raise ValueError('Frontend non construit : lancer la phase frontend avant deploy.')
    if not NGINX.is_file():
        raise ValueError('Nginx absent : lancer la phase dependencies.')
    print('Installation de la configuration Nginx et validation (nginx -t).', flush=True)
    install_nginx(target)
    warn_default_site(config)
    print('Installation des unités systemd et redémarrage des services.', flush=True)
    install_units(target)
    command('sudo', 'systemctl', 'daemon-reload')
    command('sudo', 'systemctl', 'enable', *SERVICES)
    command('sudo', 'systemctl', 'restart', *SERVICES)
    # Nuxt répond : relever ses scripts en ligne avant de recharger Nginx, pour que la CSP corresponde au build.
    port = config['nuxt']['port']
    wait_for(f'Nuxt http://127.0.0.1:{port}/', lambda: 200 <= http_status(f'http://127.0.0.1:{port}/') < 400)
    added = add_served_hashes(config, fetch(f'http://127.0.0.1:{port}/'))
    if added:
        print(f'Empreintes CSP des scripts en ligne de Nuxt ajoutées automatiquement : {len(added)}.', flush=True)
        content = render(config, node=os.environ.get('ANIMMALLE_NODE'))
        for name, value in content.items():
            path = target / name
            path.write_text(value)
            path.chmod(0o600)
        install_nginx(target)
    command('sudo', 'systemctl', 'enable', 'nginx')
    # reload échoue si Nginx est arrêté : reload-or-restart couvre les deux cas.
    command('sudo', 'systemctl', 'reload-or-restart', 'nginx')
    verify(config)
    print('Services applicatifs redémarrés, Nginx rechargé et routage vérifié.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, RuntimeError) as error:
        # Messages rédigés par ce script ou sortie de nginx -t : aucun secret.
        print(f'Déploiement arrêté : {error}', file=sys.stderr)
        sys.exit(1)
    except KeyError as error:
        print(f'Déploiement arrêté : clé {error} absente du YAML (voir config_principal.example.yaml).', file=sys.stderr)
        sys.exit(1)
    except Exception as error:
        print(f'Déploiement arrêté ({type(error).__module__}.{type(error).__name__}) : vérifier le YAML, les prérequis '
              'et les journaux système. Aucun secret affiché.', file=sys.stderr)
        sys.exit(1)
