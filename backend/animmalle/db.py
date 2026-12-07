"""Moteur SQLAlchemy et session par requête."""
from flask import g
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from . import search
from .config import load_database_url


def init_db(app, config_path, *, engine=None):
    """Prépare le moteur et ouvre/ferme une session `g.db` par requête.

    À appeler avant `install_auth` : la session doit être ouverte avant la garde d'authentification.
    """
    db_engine = engine if engine is not None else create_engine(
        load_database_url(config_path), pool_pre_ping=True, hide_parameters=True)
    search.install(db_engine)
    app.extensions['db_engine'] = db_engine
    app.extensions['db_sessions'] = sessionmaker(db_engine, expire_on_commit=False)

    @app.before_request
    def open_session():
        g.db = app.extensions['db_sessions']()

    @app.teardown_request
    def close_session(error):
        if 'db' in g:
            g.db.rollback()
            g.db.close()
