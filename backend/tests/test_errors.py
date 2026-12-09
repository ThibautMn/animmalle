"""Réponses d'erreur JSON de animmalle.errors."""

import unittest

from flask import Flask

from animmalle.errors import error_response


class ErrorResponseTest(unittest.TestCase):
    """Tests de la forme des réponses d'erreur."""

    def test_forme_de_la_reponse(self):
        """La réponse contient le code, le message et le statut."""
        with Flask(__name__).app_context():
            reponse, statut = error_response('conflict', 'Message.', 409)
            self.assertEqual(statut, 409)
            self.assertEqual(reponse.get_json(), {'error': {'code': 'conflict', 'message': 'Message.'}})

    def test_cles_supplementaires(self):
        """Les clés supplémentaires sont ajoutées à l'objet d'erreur."""
        with Flask(__name__).app_context():
            reponse, _ = error_response('validation', 'Invalide.', 422, fields={'x': ['Requis.']})
            self.assertEqual(reponse.get_json()['error']['fields'], {'x': ['Requis.']})
