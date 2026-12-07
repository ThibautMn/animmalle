"""En-têtes communs des réponses : CORS, absence de cache et `nosniff`."""

from flask import request


def register_response_headers(app, settings):
    frontend_origin = settings['public']['frontend_url'].rstrip('/')

    @app.after_request
    def headers(response):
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
        return response
