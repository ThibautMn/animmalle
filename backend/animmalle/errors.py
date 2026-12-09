"""Réponses d'erreur JSON de l'API et gestionnaires d'erreurs Flask."""

from flask import current_app, g, jsonify
from marshmallow import ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge


def error_response(code, message, status, **extra):
    """Construit une réponse d'erreur JSON `{'error': {'code', 'message', …}}`.

    Paramètres :
        code : code court de l'erreur (ex. `validation`, `404`).
        message : message lisible destiné à l'utilisateur.
        status : code HTTP de la réponse.
        **extra : clés supplémentaires ajoutées à l'objet d'erreur (ex. `fields`).

    Retourne :
        le couple (réponse JSON, code HTTP).
    """
    return jsonify(error={'code': code, 'message': message, **extra}), status


def register_error_handlers(app):
    """Enregistre les gestionnaires d'erreurs, du plus spécifique au plus général.

    Paramètres :
        app : application Flask qui reçoit les gestionnaires.

    Retourne :
        rien.
    """

    @app.errorhandler(ValidationError)
    def validation_error(error):
        """Erreur de validation Marshmallow : 422 avec le détail par champ.

        Paramètres :
            error : exception `ValidationError` levée.

        Retourne :
            la réponse d'erreur JSON (422).
        """
        return error_response('validation', 'Données invalides.', 422, fields=error.messages)

    @app.errorhandler(IntegrityError)
    def integrity_error(error):
        """Contrainte d'intégrité violée (doublon, élément encore référencé) : annule la transaction, 409.

        Paramètres :
            error : exception `IntegrityError` levée.

        Retourne :
            la réponse d'erreur JSON (409).
        """
        g.db.rollback()
        return error_response('conflict', 'Valeur déjà utilisée ou élément encore référencé.', 409)

    @app.errorhandler(SQLAlchemyError)
    def database_error(error):
        """Erreur de base de données : annule la transaction, 503.

        Paramètres :
            error : exception `SQLAlchemyError` levée.

        Retourne :
            la réponse d'erreur JSON (503).
        """
        g.db.rollback()
        return error_response('database', 'Base de données indisponible.', 503)

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(error):
        """Corps de requête supérieur à la limite configurée : 413 indiquant la limite en Mo.

        Paramètres :
            error : exception `RequestEntityTooLarge` levée.

        Retourne :
            la réponse d'erreur JSON (413).
        """
        limit = current_app.config['MAX_CONTENT_LENGTH'] // (1024 * 1024)
        return error_response('413', f'Fichier trop volumineux (limite : {limit} Mo).', 413)

    @app.errorhandler(HTTPException)
    def http_error(error):
        """Erreur HTTP Flask/Werkzeug : réponse JSON, journalisation des 5xx et en-tête `Retry-After` si présent.

        Paramètres :
            error : exception `HTTPException` levée.

        Retourne :
            le couple (réponse JSON, code HTTP).
        """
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
        """Exception imprévue : journalise seulement son type et répond 500 sans détail.

        Paramètres :
            error : exception non gérée.

        Retourne :
            la réponse d'erreur JSON (500).
        """
        app.logger.error('Erreur interne backend (%s).', type(error).__name__)
        return error_response('internal', 'Erreur interne.', 500)
