import os
import subprocess
import sys
from unittest import TestCase
from gitmostwanted.app import env


class ConfigTestCase(TestCase):
    def test_detect_proper_env(self):
        self.assertEqual(env, 'Testing')

    def _import_app(self, secret_key):
        environ = {
            **os.environ, 'GMW_APP_ENV': 'production', 'GMW_SQLALCHEMY_DATABASE_URI': 'sqlite://'
        }
        environ.pop('GMW_APP_SETTINGS', None)
        if secret_key is not None:
            environ['GMW_SECRET_KEY'] = secret_key
        return subprocess.run(
            [sys.executable, '-c', 'import gitmostwanted.app'],
            env=environ, capture_output=True, text=True
        )

    def test_production_is_default(self):
        environ = {k: v for k, v in os.environ.items() if not k.startswith('GMW_')}
        result = subprocess.run(
            [sys.executable, '-c', 'import gitmostwanted.app'],
            env=environ, capture_output=True, text=True
        )
        self.assertIn('SECRET_KEY must be set to a random value', result.stderr)

    def test_reject_weak_secret_key_in_production(self):
        for key in (None, 'secret_key'):
            result = self._import_app(key)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('SECRET_KEY must be set to a random value', result.stderr)
        self.assertEqual(self._import_app('a-random-value').returncode, 0)
