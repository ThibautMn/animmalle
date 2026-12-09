"""Rattachement des animations et commentaires historiques au compte de leur auteur.

Les lignes antérieures à la migration `0017_auteur_compte` n'ont que le nom de leur auteur. Cette commande les
rattache au compte qui porte **exactement** ce nom, uniquement s'il est unique ; les noms sans compte ou portés par
plusieurs comptes sont listés et laissés tels quels (aucune ligne n'est jamais attribuée au hasard).

Usage (jamais lancé automatiquement) :
    PYTHONPATH=backend .venv/bin/python -m animmalle.auteurs           # simulation : compte seulement
    PYTHONPATH=backend .venv/bin/python -m animmalle.auteurs --apply   # applique, après sauvegarde de la base
"""

import argparse
import logging
import sys

from sqlalchemy import create_engine, func, select, update
from sqlalchemy.orm import Session

from .config import CONFIG_PATH, load_database_url
from .models import Animation, Commentaire, Utilisateur

LOGGER = logging.getLogger('animmalle.auteurs')

NAME_COLUMNS = ((Animation, 'auteurs'), (Commentaire, 'auteur'))


def attach_legacy_authors(db, *, apply=False):
    """Rattache les animations et commentaires historiques au compte portant exactement le nom de leur auteur.

    Paramètres :
        db : session SQLAlchemy ; le commit reste à l'appelant.
        apply : si vrai, écrit les rattachements ; sinon simple simulation.

    Retourne :
        {'rattaches': {table : lignes}, 'sans_compte': [noms], 'ambigus': [noms]}.
    """
    owners = {}
    for name, count in db.execute(select(Utilisateur.nom, func.count()).group_by(Utilisateur.nom)):
        owners[name] = None if count > 1 else db.scalar(select(Utilisateur.id).where(Utilisateur.nom == name))
    result = {'rattaches': {}, 'sans_compte': set(), 'ambigus': set()}
    for model, column in NAME_COLUMNS:
        name_column = getattr(model, column)
        attached = 0
        for name in db.scalars(select(name_column).where(model.fk_auteur_id.is_(None)).distinct()):
            if name not in owners:
                result['sans_compte'].add(name)
            elif owners[name] is None:
                result['ambigus'].add(name)
            else:
                count = db.scalar(
                    select(func.count()).select_from(model).where(model.fk_auteur_id.is_(None), name_column == name)
                )
                attached += count
                if apply:
                    db.execute(
                        update(model)
                        .where(model.fk_auteur_id.is_(None), name_column == name)
                        .values(fk_auteur_id=owners[name])
                    )
        result['rattaches'][model.__tablename__] = attached
        LOGGER.info('%s : %d ligne(s) %s', model.__tablename__, attached, 'rattachée(s)' if apply else 'à rattacher')
    result['sans_compte'], result['ambigus'] = sorted(result['sans_compte']), sorted(result['ambigus'])
    return result


def main(argv=None):
    """Point d'entrée en ligne de commande : simulation par défaut, `--apply` pour écrire après sauvegarde.

    Paramètres :
        argv : arguments de la ligne de commande (par défaut `sys.argv`).

    Retourne :
        le code de sortie (0).
    """
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--apply', action='store_true', help='écrire les rattachements (sinon simulation)')
    parser.add_argument('--config', default=str(CONFIG_PATH))
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(message)s')
    engine = create_engine(load_database_url(args.config), hide_parameters=True)
    with Session(engine) as db:
        result = attach_legacy_authors(db, apply=args.apply)
        if args.apply:
            db.commit()
    print(
        ('Appliqué' if args.apply else 'Simulation')
        + ' : '
        + ', '.join(f'{k}={v}' for k, v in result['rattaches'].items())
    )
    print(f'Noms sans compte ({len(result["sans_compte"])}) : {result["sans_compte"]}')
    print(f'Noms portés par plusieurs comptes ({len(result["ambigus"])}) : {result["ambigus"]}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
