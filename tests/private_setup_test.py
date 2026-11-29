import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('private_setup', Path(__file__).resolve().parents[1] / 'deploy/private/setup.py')
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)
vision_spec = importlib.util.spec_from_file_location('vision_configuration', Path(__file__).resolve().parents[1] / 'deploy/private/configure_vision.py')
vision = importlib.util.module_from_spec(vision_spec)
vision_spec.loader.exec_module(vision)


class SetupTests(unittest.TestCase):
    def test_vision_configuration_hashes_password_and_keeps_file_private(self):
        import base64
        import hashlib
        password = 'test-only-phrase-for-vision'
        result = vision.configuration('pdo', password, 'sk-test-only-not-an-actual-key')
        user = json.loads(result['AUTH_USERS_JSON'])['users'][0]
        raw = lambda value: base64.urlsafe_b64decode(value+'='*((4-len(value)%4)%4))
        self.assertEqual(raw(user['hash']), hashlib.pbkdf2_hmac('sha256', password.encode(), raw(user['salt']), 100000))
        self.assertNotIn(password, json.dumps(result))
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / '.vision.env'
            vision.save(target, result)
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            self.assertNotIn(password, target.read_text())

    def test_vision_rejects_invalid_key_password_and_username(self):
        for args in [('pdo', 'short', 'sk-test-only-long-fake-key'), ('pdo', 'long-test-password', 'invalid'), ('../pdo', 'long-test-password', 'sk-test-only-long-fake-key')]:
            with self.assertRaises(ValueError):
                vision.configuration(*args)
    def test_private_addresses_only(self):
        for ip in ['192.168.1.110', '10.0.0.2', '172.16.0.4']:
            self.assertEqual(setup.validate_host(ip), ip)
        for ip in ['0.0.0.0', '127.0.0.1', '8.8.8.8', '192.0.2.1', '::1', 'example.com']:
            with self.assertRaises(ValueError):
                setup.validate_host(ip)

    def test_dotenv_round_trip_special_characters(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            values = {'GARMIN_PASSWORD': "a$HOME${EXPAND}'quoted'\\backslash\nline\\", 'GARMIN_EMAIL': 'fake@example.invalid'}
            (path / '.env').write_text(setup.dotenv(values))
            (path / 'compose.yaml').write_text('services:\n  test:\n    image: python:3.12-slim\n    env_file: .env\n')
            command = ['docker', 'compose', '-f', str(path / 'compose.yaml')]
            try:
                code = "import os,json;print(json.dumps({k:os.environ[k] for k in ['GARMIN_EMAIL','GARMIN_PASSWORD']}))"
                result = subprocess.check_output(command + ['run', '--rm', '--no-deps', '--entrypoint', 'python', 'test', '-c', code])
                self.assertEqual(json.loads(result), values)
            finally:
                subprocess.run(command + ['down'], check=True, stdout=subprocess.DEVNULL)


    def test_existing_installation_never_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder);(path / '.env').write_text('existing')
            with patch.object(setup, 'run') as run:
                with self.assertRaises(ValueError):
                    setup.prepare(path, '192.168.1.110', 'rowing-fit-merge')
                run.assert_not_called()
            self.assertEqual((path / '.env').read_text(), 'existing')

    def test_prepare_reads_only_required_credentials_and_copies_tokens(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            metadata = [{'Config': {'Env': ['GARMIN_EMAIL=fake@example.invalid', 'GARMIN_PASSWORD=fake-password', 'ROWING_API_KEY=must-not-copy', 'GARMINTOKENS=/data/tokens']}}]
            with patch.object(setup, 'run', return_value=json.dumps(metadata)) as run:
                setup.prepare(path, '192.168.1.110', 'rowing-fit-merge')
            content = (path / '.env').read_text()
            self.assertNotIn('ROWING_API_KEY', content)
            self.assertNotIn('must-not-copy', content)
            self.assertIn('APP_SPORT_API_KEY', content)
            self.assertEqual((path / '.env').stat().st_mode & 0o777, 0o600)
            run.assert_any_call('docker', 'cp', 'rowing-fit-merge:/data/tokens/.', str(path / 'data/tokens'))


if __name__ == '__main__':
    unittest.main()
