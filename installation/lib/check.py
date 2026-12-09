"""Contrôle préalable sans sudo ni modification : YAML, permissions et rendu du déploiement.

Toutes les validations de la configuration sont faites ici, avant toute action système,
pour qu'une erreur de YAML soit signalée au début de l'installation et non au milieu.
Sortie standard : faits utiles au script Bash, au format CLE=valeur. Erreurs : stderr.
"""

import os
from pathlib import Path
import stat
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

LOCAL_HOSTS = {'localhost', '127.0.0.1', '::1'}


def is_local(url):
    """Indique si PostgreSQL tourne sur cette machine (administré via le compte système postgres, quel que soit le port).

    Paramètre : url, URL SQLAlchemy de connexion (attribut host).
    Sortie : True si l'hôte est localhost, 127.0.0.1 ou ::1, sinon False.
    """
    return url.host in LOCAL_HOSTS


def check_file(path):
    """Vérifie que le YAML de configuration existe et que ses permissions protègent les secrets.

    Paramètre : path, chemin (Path) de config_principal.yaml.
    Sortie : aucune ; lève ValueError si le fichier est absent, appartient à un autre compte
    ou est lisible par le groupe ou les autres (seuls 600 ou 400 sont acceptés).
    """
    if not path.is_file():
        raise ValueError('Créer installation/config_principal.yaml depuis config_principal.example.yaml, puis chmod 600.')
    info = path.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError('installation/config_principal.yaml doit appartenir au compte courant avec les permissions 600 ou 400 (chmod 600).')


def check_database(path):
    """Valide la section postgresql du YAML (via le backend) et refuse les valeurs d'exemple ou les bases système.

    Paramètre : path, chemin (Path) de config_principal.yaml.
    Sortie : l'URL SQLAlchemy de connexion ; lève ValueError si le mot de passe est encore « REMPLACER »
    ou si la base visée est postgres, template0 ou template1.
    """
    from animmalle.config import load_database_url

    url = load_database_url(path)
    if url.password == 'REMPLACER':
        raise ValueError('Renseigner postgresql.password dans le YAML.')
    if url.database in {'postgres', 'template0', 'template1'}:
        raise ValueError('postgresql.database : choisir une base applicative distincte des bases système.')
    return url


def load_deploy_config(path):
    """Charge la configuration complète nécessaire au déploiement.

    Paramètre : path, chemin (Path) de config_principal.yaml.
    Sortie : dictionnaire des paramètres validés par le backend, complété des sections brutes nginx et nuxt ;
    lève ValueError si l'une de ces deux sections manque ou n'est pas un dictionnaire.
    """
    import yaml
    from animmalle.config import load_settings

    config = load_settings(path)
    raw = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    for key in ('nginx', 'nuxt'):
        if not isinstance(raw.get(key), dict):
            raise ValueError(f'Section {key} requise dans le YAML (voir config_principal.example.yaml).')
        config[key] = raw[key]
    return config


def missing_keys(example, actual, prefix=''):
    """Repère les clés de l'exemple de configuration absentes du YAML réel.

    Paramètres : example, dictionnaire de l'exemple ; actual, dictionnaire du YAML réel ;
    prefix, préfixe du chemin pointé (usage interne de la récursion).
    Sortie : liste de chemins pointés (ex. « backend.sandbox ») ; seuls les sous-dictionnaires sont
    comparés récursivement, les listes et valeurs libres ne le sont pas.
    """
    missing = []
    for key, value in example.items():
        path = f'{prefix}{key}'
        if key not in actual:
            missing.append(path)
        elif isinstance(value, dict) and isinstance(actual[key], dict):
            missing += missing_keys(value, actual[key], f'{path}.')
    return missing


def advice(path):
    """Établit les recommandations de sécurité issues des chantiers (sans effet sur la validité du YAML).

    Paramètre : path, chemin (Path) de config_principal.yaml.
    Sortie : liste de phrases en français (clés absentes, sandbox, proxy.x_for, cookie_secure, CSP, OIDC) ;
    liste vide si la configuration suit toutes les recommandations.
    """
    import yaml

    raw = yaml.safe_load(Path(path).read_text(encoding='utf-8')) or {}
    example = yaml.safe_load((ROOT / 'installation/config_principal.example.yaml').read_text(encoding='utf-8'))
    notes = []
    absent = [key for key in missing_keys(example, raw) if not key.startswith('auth.')]
    if absent:
        notes.append('clés de config_principal.example.yaml absentes du YAML (valeurs par défaut appliquées) : ' + ', '.join(absent))
    backend = raw.get('backend') or {}
    if backend.get('sandbox', 'auto') != 'bwrap':
        notes.append('backend.sandbox n\'est pas « bwrap » : en production, l\'imposer pour refuser toute conversion non isolée.')
    x_for = (raw.get('proxy') or {}).get('x_for', 0)
    if not isinstance(x_for, int) or x_for < 1:
        notes.append('proxy.x_for vaut 0 : derrière Nginx, mettre 1 (ou le nombre de relais), sinon le quota de connexions par IP bloque tous les utilisateurs ensemble.')
    if backend.get('cookie_secure') is False:
        notes.append('backend.cookie_secure vaut false : à réserver à un accès HTTP local.')
    if (raw.get('nginx') or {}).get('csp_mode', 'report-only') != 'enforce':
        notes.append('nginx.csp_mode vaut report-only : la CSP ne bloque rien ; passer en enforce (les empreintes des scripts de Nuxt sont relevées automatiquement au déploiement).')
    oidc = (raw.get('auth') or {}).get('oidc') or {}
    if oidc.get('discovery_url') and oidc.get('allow_http'):
        notes.append('auth.oidc.allow_http est actif : développement uniquement.')
    return notes


def main(argv):
    """Point d'entrée : exécute le contrôle demandé.

    Paramètre : argv, liste d'un seul mot : « database » (YAML et connexion), « full » (idem, plus le rendu
    Nginx/systemd) ou « advice » (recommandations).
    Sortie : affiche PG_LOCAL=0|1 et PG_PORT=… (database, full) ou une recommandation par ligne (advice) ;
    lève ValueError si l'argument ou la configuration est invalide.
    """
    from animmalle.config import CONFIG_PATH

    if argv not in (['database'], ['full'], ['advice']):
        raise ValueError('Utilisation : check.py database|full|advice')
    check_file(CONFIG_PATH)
    if argv == ['advice']:
        for note in advice(CONFIG_PATH):
            print(note)
        return
    url = check_database(CONFIG_PATH)
    facts = {'PG_LOCAL': '1' if is_local(url) else '0', 'PG_PORT': str(url.port)}
    if argv == ['full']:
        import deploy

        config = load_deploy_config(CONFIG_PATH)
        # Node peut ne pas encore être installé : un chemin fictif suffit à valider le rendu.
        deploy.render(config, node=os.environ.get('ANIMMALLE_NODE') or '/usr/bin/node')
    for key, value in facts.items():
        print(f'{key}={value}')


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except ValueError as error:
        print(f'Configuration invalide : {error}', file=sys.stderr)
        sys.exit(1)
    except KeyError as error:
        print(f'Configuration invalide : clé {error} absente du YAML (voir config_principal.example.yaml).', file=sys.stderr)
        sys.exit(1)
    except Exception as error:
        # Les messages externes peuvent contenir des secrets : seul le type est affiché.
        print(f'Contrôle de configuration impossible ({type(error).__module__}.{type(error).__name__}).', file=sys.stderr)
        sys.exit(1)
