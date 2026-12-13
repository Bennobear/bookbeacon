import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from bookorbit_rpc.config import CLIENT_ID, Settings, load_config
from bookorbit_rpc.reading import ReadingActivity, presence_payload, select_recent
from bookorbit_rpc.updates import latest_release


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings('http://localhost:3000', 'test', CLIENT_ID)
        self.now = datetime.now(timezone.utc)
        self.activity = ReadingActivity(1, 'A book', 'An author', 42.123456, self.now)

    def test_progress(self):
        self.assertEqual(
            presence_payload(self.activity, self.settings)['state'],
            'An author • 42%',
        )

    def test_idle(self):
        self.assertEqual(select_recent([self.activity], self.now, 900), self.activity)
        self.assertIsNone(select_recent([self.activity], self.now + timedelta(seconds=900), 900))

    def test_default_id_and_poll(self):
        with TemporaryDirectory() as folder:
            config = load_config(str(Path(folder) / 'settings.ini'))
            config['bookorbit_host'] = 'http://localhost:3000'
            config['bookorbit_api_key'] = 'test'
            config['discord_client_id'] = ''
            settings = Settings.from_config(config)
            self.assertEqual(settings.client_id, CLIENT_ID)
            self.assertEqual(settings.polling_rate, 5)

    @patch('bookorbit_rpc.updates.__version__', '1.2.3')
    @patch('bookorbit_rpc.updates.requests.get')
    def test_release(self, get):
        response = Mock(status_code=200)
        get.return_value = response
        for tag, expected in [
            ('v1.10.0', '1.10.0'),
            ('v1.2.4', '1.2.4'),
            ('v1.2.3', None),
            ('v1.2.2', None),
            ('v2.0.0rc1', None),
        ]:
            response.json.return_value = {'tag_name': tag}
            release = latest_release()
            self.assertEqual(release.version if release else None, expected)
        response.status_code = 404
        self.assertIsNone(latest_release())


if __name__ == '__main__':
    unittest.main()
