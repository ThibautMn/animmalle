"""API JSON : un blueprint par domaine, tous enregistrés sous `/api`.

Les noms d'endpoint Flask sont préfixés par le blueprint (`animations.animation`, `media.media`…).
"""

from ..account_routes import accounts_api
from . import animations, auth, banners, media, outils, pages, search, stats, system, taxhub, thesaurus

BLUEPRINTS = (
    system.bp,
    auth.bp,
    banners.bp,
    animations.bp,
    media.bp,
    outils.bp,
    search.bp,
    thesaurus.bp,
    pages.bp,
    stats.bp,
    taxhub.bp,
    accounts_api,
)


def register_blueprints(app, prefix='/api'):
    for blueprint in BLUEPRINTS:
        app.register_blueprint(blueprint, url_prefix=prefix)
