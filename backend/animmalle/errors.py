"""Réponses d'erreur JSON de l'API et gestionnaires d'erreurs Flask."""

from flask import current_app, g, jsonify
from marshmallow import ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge


def error_response(code, message, status, **extra):
    """Réponse `{'error': {'code', 'message', …}}` ; `extra` ajoute des clés (ex. `fields`)."""
    return jsonify(error={'code': code, 'message': message, **extra}), status


def register_error_handlers(app):
    """Enregistre les gestionnaires, du plus spécifique au plus général."""

    @app.errorhandler(ValidationError)
    def validation_error(error):
        return error_response('validation', 'Données invalides.', 422, fields=error.messages)

    @app.errorhandler(IntegrityError)
    def integrity_error(error):
        g.db.rollback()
        return error_response('conflict', 'Valeur déjà utilisée ou élément encore référencé.', 409)

    @app.errorhandler(SQLAlchemyError)
    def database_error(error):
        g.db.rollback()
        return error_response('database', 'Base de données indisponible.', 503)

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(error):
        limit = current_app.config['MAX_CONTENT_LENGTH'] // (1024 * 1024)
        return error_response('413', f'Fichier trop volumineux (limite : {limit} Mo).', 413)

    @app.errorhandler(HTTPException)
    def http_error(error):
        if error.code and error.code >= 500:
            # Messages rédigés par l'application (jamais de secret) : indispensables pour diagnostiquer une panne.
            app.logger.warning('Réponse %s : %s', error.code, error.description)
        response, status = error_response(str(error.code), error.description, error.code)
        if getattr(error, 'retry_after', None):
            response.headers['Retry-After'] = str(int(error.retry_after))
        return response, status

    @app.errorhandler(Exception)
    def unexpected_error(error):
        # Ne pas journaliser la requête, les paramètres SQL ou l'exception brute.
        app.logger.error('Erreur interne backend (%s).', type(error).__name__)
        return error_response('internal', 'Erreur interne.', 500)
