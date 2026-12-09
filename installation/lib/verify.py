"""Contrôles du schéma et des données après une mise à jour du code.

Sortie standard : faits au format CLE=valeur pour install.sh (jamais de secret). Erreurs : stderr.
Commandes :
  migrations          état d'Alembic (MIGRATION_STATE=ok|behind|empty|unmanaged|unreachable) et paramètres non secrets
                      de connexion pour documenter la sauvegarde ;
  backup CHEMIN       sauvegarde pg_dump (format custom) dans CHEMIN, en 600, mot de passe transmis par l'environnement ;
  data [--apply-cleanup]
                      lignes à nettoyer (animmalle.cleanup) et à rattacher (animmalle.auteurs) ; lecture seule, sauf
                      le nettoyage des champs riches avec --apply-cleanup (non destructif : contenus assainis).
"""

import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
sys.path.insert(0, str(Path(__file__).resolve().parent))


def database_url():
    """Lit l'URL de connexion PostgreSQL dans le YAML central.

    Paramètre : aucun.
    Sortie : URL SQLAlchemy (hôte, port, utilisateur, mot de passe, base).
    """
    from animmalle.config import CONFIG_PATH, load_database_url

    return load_database_url(CONFIG_PATH)


def migration_state(url):
    """Compare la révision Alembic de la base à celle des migrations du code.

    Paramètre : url, URL SQLAlchemy de connexion.
    Sortie : tuple (état, révisions de la base, révisions du code) ; état vaut « ok » (à jour), « behind » (en retard),
    « empty » (aucune table), « unmanaged » (tables sans alembic_version) ou « unreachable » (connexion impossible).
    """
    from restore import head_revisions
    from sqlalchemy import create_engine, inspect, text
    from sqlalchemy.exc import OperationalError

    heads = head_revisions()
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as connection:
            tables = inspect(connection).get_table_names(schema='public')
            if not tables:
                return 'empty', [], heads
            if 'alembic_version' not in tables:
                return 'unmanaged', [], heads
            current = sorted(connection.execute(text('SELECT version_num FROM alembic_version')).scalars())
    except OperationalError:
        return 'unreachable', [], heads
    finally:
        engine.dispose()
    return ('ok' if current == heads else 'behind'), current, heads


def print_migrations():
    """Affiche l'état des migrations et les paramètres non secrets de connexion, pour install.sh.

    Paramètre : aucun.
    Sortie : aucune valeur ; écrit des lignes CLE=valeur (MIGRATION_STATE, MIGRATION_CURRENT, MIGRATION_HEAD,
    DB_HOST, DB_PORT, DB_USER, DB_NAME) sur la sortie standard, jamais le mot de passe.
    """
    url = database_url()
    state, current, heads = migration_state(url)
    facts = {
        'MIGRATION_STATE': state,
        'MIGRATION_CURRENT': ','.join(current) or '-',
        'MIGRATION_HEAD': ','.join(heads),
        'DB_HOST': url.host,
        'DB_PORT': url.port,
        'DB_USER': url.username,
        'DB_NAME': url.database,
    }
    for key, value in facts.items():
        print(f'{key}={value}')


def backup(target):
    """Sauvegarde la base avec pg_dump (format custom) ; le mot de passe passe par PGPASSWORD, jamais par la ligne de commande.

    Paramètre : target, chemin du fichier à créer (permissions 600) ; il ne doit pas déjà exister.
    Sortie : aucune valeur ; affiche BACKUP_FILE=chemin. Lève ValueError si pg_dump est introuvable ou échoue
    (le fichier partiel est alors supprimé).
    """
    url = database_url()
    if not shutil.which('pg_dump'):
        raise ValueError('pg_dump est introuvable (paquet postgresql-client).')
    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PGPASSWORD=url.password or '')
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'wb') as output:
        result = subprocess.run(
            ['pg_dump', '-Fc', '-h', str(url.host), '-p', str(url.port), '-U', url.username, url.database],
            stdout=output, stderr=subprocess.PIPE, env=env,
        )
    if result.returncode:
        path.unlink(missing_ok=True)
        message = result.stderr.decode('utf-8', 'replace').strip().splitlines()[-1:] or ['échec sans message']
        raise ValueError(f'Sauvegarde pg_dump impossible : {message[0]}')
    print(f'BACKUP_FILE={path}')


def data(apply_cleanup):
    """Contrôle les données historiques : champs riches à nettoyer et auteurs à rattacher à un compte.

    Paramètre : apply_cleanup, booléen ; si vrai, assainit d'abord les champs riches (non destructif) et valide.
    Sortie : aucune valeur ; écrit DATA=skipped si le schéma n'est pas à jour, sinon CLEANUP_APPLIED (si demandé),
    CLEANUP_PENDING, AUTEURS_PENDING, AUTEURS_SANS_COMPTE et AUTEURS_AMBIGUS au format CLE=valeur.
    """
    from animmalle.auteurs import attach_legacy_authors
    from animmalle.cleanup import clean_stored_rich
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    url = database_url()
    state, current, heads = migration_state(url)
    if state != 'ok':
        print('DATA=skipped')
        return
    engine = create_engine(url, hide_parameters=True)
    try:
        with Session(engine) as db:
            if apply_cleanup:
                applied = clean_stored_rich(db, apply=True)
                db.commit()
                print(f'CLEANUP_APPLIED={sum(applied.values())}')
            pending = clean_stored_rich(db)
            authors = attach_legacy_authors(db)
    finally:
        engine.dispose()
    print(f'CLEANUP_PENDING={sum(pending.values())}')
    print(f'AUTEURS_PENDING={sum(authors["rattaches"].values())}')
    print(f'AUTEURS_SANS_COMPTE={len(authors["sans_compte"])}')
    print(f'AUTEURS_AMBIGUS={len(authors["ambigus"])}')


def main(argv):
    """Point d'entrée : aiguille vers la commande demandée.

    Paramètre : argv, arguments de la ligne de commande : « migrations », « backup CHEMIN » ou
    « data [--apply-cleanup] ».
    Sortie : aucune valeur ; lève ValueError (message d'utilisation) si la commande est inconnue.
    """
    if argv == ['migrations']:
        print_migrations()
    elif len(argv) == 2 and argv[0] == 'backup':
        backup(argv[1])
    elif argv in (['data'], ['data', '--apply-cleanup']):
        data('--apply-cleanup' in argv)
    else:
        raise ValueError('Utilisation : verify.py migrations | backup CHEMIN | data [--apply-cleanup]')


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except ValueError as error:
        print(error, file=sys.stderr)
        sys.exit(1)
    except Exception as error:
        # Les messages du pilote ou de SQL peuvent contenir des secrets : seul le type est affiché.
        print(f'Vérification impossible ({type(error).__module__}.{type(error).__name__}).', file=sys.stderr)
        sys.exit(1)
