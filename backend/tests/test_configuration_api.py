"""Validation de la configuration à la création de l'application."""

import copy
from unittest.mock import patch

import yaml
from base import ROOT, ApiTestCase

from animmalle.config import load_settings


class ConfigurationApiTests(ApiTestCase):
    """Tests de la configuration appliquée à l'API et à Gunicorn."""

    def test_configuration_validation(self):
        """La configuration Gunicorn est lue depuis le YAML central validé."""
        import runpy

        with patch('animmalle.config.load_settings', return_value=load_settings(self.config_path)):
            config = runpy.run_path(str(ROOT / 'backend/gunicorn.conf.py'))
            self.assertEqual(config['bind'], '127.0.0.1:8000')
            self.assertEqual(config['forwarded_allow_ips'], '')
        settings = copy.deepcopy(self.settings)
        settings['proxy']['x_for'] = True
        self.config_path.write_text(yaml.safe_dump(settings))
        with self.assertRaises(ValueError):
            load_settings(self.config_path)
        settings = copy.deepcopy(self.settings)
        settings['paths']['uploads'] = 'ancien_animalle/static/upload'
        self.config_path.write_text(yaml.safe_dump(settings))
        with self.assertRaises(ValueError):
            load_settings(self.config_path)
