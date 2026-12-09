"""En-têtes communs des réponses : CORS, absence de cache, `nosniff`, CSP et politique de référent."""

from flask import request

# Réponses JSON : rien à charger ni à afficher, aucun cadre.
CSP_API = "default-src 'none'; frame-ancestors 'none'"
# Fichiers servis inline (aperçus, vignettes, bannières, pictogrammes) : le frontend, d'une autre origine, les
# affiche dans <img>, <audio>, <video> ou <iframe> ; seule son origine peut les encadrer, aucun script n'y est exécuté.
CSP_FILE = (
    "default-src 'none'; img-src 'self'; media-src 'self'; object-src 'self'; "
    "style-src 'unsafe-inline'; frame-ancestors {origin}"
)


def register_response_headers(app, settings):
    """Ajoute à chaque réponse les en-têtes CORS (origine du frontend uniquement), de cache, de sécurité et la CSP.

    Paramètres :
        app : application Flask où enregistrer le hook `after_request`.
        settings : configuration chargée ; `public.frontend_url` donne l'origine autorisée.

    Retourne :
        rien.
    """
    frontend_origin = settings['public']['frontend_url'].rstrip('/')

    @app.after_request
    def headers(response):
        """Complète la réponse : CORS si l'origine est celle du frontend, `no-store`, `nosniff`, référent et CSP.

        Paramètres :
            response : réponse Flask en cours d'émission.

        Retourne :
            la même réponse, enrichie des en-têtes.
        """
        origin = request.headers.get('Origin')
        if origin == frontend_origin:
            response.headers['Access-Control-Allow-Origin'] = origin
            response.headers['Access-Control-Allow-Credentials'] = 'true'
            response.headers['Access-Control-Expose-Headers'] = 'Content-Disposition'
            response.headers['Access-Control-Allow-Headers'] = 'Content-Type, X-CSRF-Token'
            response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
            response.vary.add('Origin')
        # Seules les vignettes (cache privé explicite) échappent à no-store.
        if not response.headers.get('Cache-Control', '').startswith('private, max-age='):
            response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Cross-Origin-Resource-Policy'] = 'same-site'
        if response.headers.get('Content-Disposition', '').startswith('inline'):
            response.headers['Content-Security-Policy'] = CSP_FILE.format(origin=frontend_origin)
        else:
            response.headers['Content-Security-Policy'] = CSP_API
        return response
