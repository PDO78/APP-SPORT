import importlib.util
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location('strava_configuration',Path(__file__).resolve().parents[1]/'deploy/private/configure_strava.py')
configuration=importlib.util.module_from_spec(spec);spec.loader.exec_module(configuration)


class StravaConfigurationTests(unittest.TestCase):
    def test_preserves_existing_secrets_and_writes_only_oauth_configuration(self):
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'.env';original='APP_SPORT_API_KEY="keep-existing-key"\nGARMIN_PASSWORD="keep-existing-password"\n'
            target.write_text(original)
            configuration.configure(target,'12345','private-test-client-secret-$-value')
            content=target.read_text();self.assertTrue(content.startswith(original));self.assertIn('STRAVA_CLIENT_ID="12345"',content);self.assertIn('$$',content);self.assertEqual(target.stat().st_mode & 0o777,0o600)
            configuration.configure(target,'67890','other-private-test-client-secret')
            self.assertEqual(target.read_text().count('STRAVA_CLIENT_ID='),1);self.assertEqual(list(Path(folder).glob('.strava-*')),[])
    def test_invalid_values_do_not_change_file(self):
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'.env';target.write_text('existing')
            for identity,secret in [('not-a-number','private-client-secret'),('123','short'),('123','unsafe\nsecret-value')]:
                with self.assertRaises(ValueError):configuration.configure(target,identity,secret)
                self.assertEqual(target.read_text(),'existing')


if __name__=='__main__':unittest.main()
