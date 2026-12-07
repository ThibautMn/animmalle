"""Fabrique Flask ; aucun accès à la base lors de l'import."""
from datetime import timedelta

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import CONFIG_PATH, load_settings
from .db import init_db
from .errors import register_error_handlers
from .headers import register_response_headers


def create_app(config_path=CONFIG_PATH, *, engine=None):
    settings = load_settings(config_path)
    app = Flask(__name__, static_folder=None)
    cfg = settings['backend']
    app.config.update(SECRET_KEY=cfg['secret_key'], SESSION_COOKIE_NAME='animmalle_session',
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SECURE=cfg['cookie_secure'],
                      SESSION_COOKIE_SAMESITE=cfg['cookie_samesite'],
                      PERMANENT_SESSION_LIFETIME=timedelta(hours=cfg['session_hours']),
                      MAX_CONTENT_LENGTH=cfg['max_upload_mb'] * 1024 * 1024)
    app.extensions['settings'] = settings
    init_db(app, config_path, engine=engine)
    app.wsgi_app = ProxyFix(app.wsgi_app, **settings['proxy'])

    register_error_handlers(app)
    register_response_headers(app, settings)

    from .auth import install_auth
    from .account_routes import accounts_api
    from .routes import api
    install_auth(app)
    app.register_blueprint(api, url_prefix='/api')
    app.register_blueprint(accounts_api, url_prefix='/api')
    return app
