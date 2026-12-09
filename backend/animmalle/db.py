"""Moteur SQLAlchemy et session par requête."""

from flask import g
from sqlalchemy import DateTime, create_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.sql.expression import FunctionElement

from . import search
from .config import load_database_url


class month_start(FunctionElement):
    """Premier jour du mois d'une date, tronquée par le moteur (`date_trunc` sur PostgreSQL, `strftime` sur SQLite)."""

    type = DateTime()
    inherit_cache = True
    name = 'month_start'


@compiles(month_start)
def _month_start_default(element, compiler, **kw):
    """Compile `month_start` pour PostgreSQL (`date_trunc`).

    Paramètres :
        element : l'expression `month_start` à compiler.
        compiler : compilateur SQL en cours.
        **kw : options transmises au compilateur.

    Retourne :
        le fragment SQL (texte).
    """
    return f"date_trunc('month', {compiler.process(element.clauses, **kw)})"


@compiles(month_start, 'sqlite')
def _month_start_sqlite(element, compiler, **kw):
    """Compile `month_start` pour SQLite (`strftime`), utilisé par les tests.

    Paramètres :
        element : l'expression `month_start` à compiler.
        compiler : compilateur SQL en cours.
        **kw : options transmises au compilateur.

    Retourne :
        le fragment SQL (texte).
    """
    return f"strftime('%Y-%m-01', {compiler.process(element.clauses, **kw)})"


def init_db(app, config_path, *, engine=None):
    """Prépare le moteur et ouvre/ferme une session `g.db` par requête.

    À appeler avant `install_auth` : la session doit être ouverte avant la garde d'authentification.

    Paramètres :
        app : application Flask où enregistrer le moteur, la fabrique de sessions et les hooks de requête.
        config_path : chemin du YAML dont l'URL de la base est lue (ignoré si `engine` est fourni).
        engine : moteur déjà créé (tests) ; sinon un moteur est construit depuis le YAML.

    Retourne :
        rien ; le moteur et la fabrique sont stockés dans `app.extensions`.
    """
    db_engine = (
        engine
        if engine is not None
        else create_engine(load_database_url(config_path), pool_pre_ping=True, hide_parameters=True)
    )
    search.install(db_engine)
    app.extensions['db_engine'] = db_engine
    app.extensions['db_sessions'] = sessionmaker(db_engine, expire_on_commit=False)

    @app.before_request
    def open_session():
        """Ouvre la session SQLAlchemy de la requête dans `g.db`.

        Retourne :
            rien.
        """
        g.db = app.extensions['db_sessions']()

    @app.teardown_request
    def close_session(error):
        """Annule toute transaction restée ouverte et ferme la session de la requête.

        Paramètres :
            error : exception éventuelle ayant interrompu la requête (non utilisée).

        Retourne :
            rien.
        """
        if 'db' in g:
            g.db.rollback()
            g.db.close()
