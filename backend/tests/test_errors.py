"""Réponses d'erreur JSON de animmalle.errors."""

import unittest

from flask import Flask

from animmalle.errors import error_response


class ErrorResponseTest(unittest.TestCase):
    def test_forme_de_la_reponse(self):
        with Flask(__name__).app_context():
            reponse, statut = error_response('conflict', 'Message.', 409)
            self.assertEqual(statut, 409)
            self.assertEqual(reponse.get_json(), {'error': {'code': 'conflict', 'message': 'Message.'}})

    def test_cles_supplementaires(self):
        with Flask(__name__).app_context():
            reponse, _ = error_response('validation', 'Invalide.', 422, fields={'x': ['Requis.']})
            self.assertEqual(reponse.get_json()['error']['fields'], {'x': ['Requis.']})
