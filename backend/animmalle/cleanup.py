"""Nettoyage non destructif des champs riches déjà stockés (contenus historiques ou insérés hors API).

Usage (jamais lancé automatiquement) :
    PYTHONPATH=backend .venv/bin/python -m animmalle.cleanup           # simulation : compte seulement
    PYTHONPATH=backend .venv/bin/python -m animmalle.cleanup --apply   # applique, après sauvegarde de la base

Seuls les champs dont le nettoyage change le contenu sont réécrits ; le texte brut sans balise est laissé tel quel.
"""

import argparse
import logging
import sys

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from .config import CONFIG_PATH, load_database_url
from .models import Animation, Media, OutilFacilitateur, Sequence
from .schemas import sanitize_rich

LOGGER = logging.getLogger('animmalle.cleanup')

RICH_COLUMNS = {
    Animation: ('description', 'pre_anim', 'post_anim', 'objectifs', 'public_specifique'),
    Sequence: ('objectifs', 'description', 'materiel_div'),
    Media: ('description',),
    OutilFacilitateur: ('description', 'variante', 'materiel'),
}


def clean_stored_rich(db, *, apply=False):
    """Nettoie les champs riches déjà stockés (voir `sanitize_rich`) et dénombre les lignes concernées.

    Paramètres :
        db : session SQLAlchemy ; le commit reste à l'appelant.
        apply : si vrai, écrit les valeurs nettoyées ; sinon simple simulation.

    Retourne :
        un dictionnaire {nom de table : nombre de lignes modifiées (ou à modifier)}.
    """
    counts = {}
    for model, columns in RICH_COLUMNS.items():
        changed = 0
        for row in db.scalars(select(model)):
            dirty = False
            for column in columns:
                old = getattr(row, column)
                new = sanitize_rich(old)
                if new != old:
                    dirty = True
                    if apply:
                        setattr(row, column, new)
            changed += dirty
        counts[model.__tablename__] = changed
        LOGGER.info('%s : %d ligne(s) %s', model.__tablename__, changed, 'modifiée(s)' if apply else 'à modifier')
    return counts


def main(argv=None):
    """Point d'entrée en ligne de commande : simulation par défaut, `--apply` pour écrire après sauvegarde.

    Paramètres :
        argv : arguments de la ligne de commande (par défaut `sys.argv`).

    Retourne :
        le code de sortie (0).
    """
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--apply', action='store_true', help='écrire les modifications (sinon simulation)')
    parser.add_argument('--config', default=str(CONFIG_PATH))
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(message)s')
    engine = create_engine(load_database_url(args.config), hide_parameters=True)
    with Session(engine) as db:
        counts = clean_stored_rich(db, apply=args.apply)
        if args.apply:
            db.commit()
    print(('Appliqué' if args.apply else 'Simulation') + ' : ' + ', '.join(f'{k}={v}' for k, v in counts.items()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
