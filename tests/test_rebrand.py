"""Regression checks for the application identity and legacy settings migration."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from bookbeacon.config import CLIENT_ID, get_default_paths, load_config, save_config
from bookbeacon.providers.api_debug import APITracer
from bookbeacon.startup import startup_command
from bookbeacon.updates import REPOSITORY


class RebrandTests(unittest.TestCase):
    def test_legacy_config_fallback_and_new_config_precedence(self) -> None:
        for platform, legacy_folder, new_folder in (
            ('win32', 'BookOrbit RPC', 'BookBeacon'),
            (
                'darwin',
                'Library/Application Support/BookOrbit RPC',
                'Library/Application Support/BookBeacon',
            ),
            ('linux', 'bookorbit-rpc', 'bookbeacon'),
        ):
            with self.subTest(platform=platform), TemporaryDirectory() as directory:
                base = Path(directory)
                with (
                    patch('bookbeacon.config.sys.platform', platform),
                    patch('bookbeacon.config.Path.home', return_value=base),
                    patch.dict('os.environ', {'APPDATA': directory, 'XDG_CONFIG_HOME': directory}),
                ):
                    old = base / legacy_folder / 'bookorbit_rpc.ini'
                    old.parent.mkdir(parents=True)
                    original = '[DEFAULT]\nprovider=komga\nkomga_host=http://localhost:25600\n'
                    old.write_text(original, encoding='utf-8')
                    new, log = get_default_paths()
                    self.assertEqual(Path(new), base / new_folder / 'bookbeacon.ini')
                    self.assertEqual(Path(log), base / new_folder / 'bookbeacon.log')
                    config = load_config(new)
                    self.assertEqual(config['provider'], 'komga')
                    self.assertFalse(Path(new).exists())
                    config['provider'] = 'kavita'
                    save_config(new, config)
                    self.assertEqual(load_config(new)['provider'], 'kavita')
                    self.assertEqual(old.read_text(encoding='utf-8'), original)
                    custom = load_config(str(base / 'custom.ini'))
                    self.assertEqual(custom['provider'], 'bookorbit')

    def test_explicit_config_without_home_directory(self) -> None:
        with TemporaryDirectory() as directory:
            base = Path(directory)
            existing = base / 'settings.ini'
            existing.write_text('[DEFAULT]\nprovider=komga\n', encoding='utf-8')
            with (
                patch.dict('os.environ', {}, clear=True),
                patch('bookbeacon.config.Path.home', side_effect=RuntimeError('No home')),
            ):
                self.assertEqual(load_config(str(existing))['provider'], 'komga')
                self.assertEqual(load_config(str(base / 'missing.ini'))['provider'], 'bookorbit')
                self.assertEqual(load_config(str(base / 'bookbeacon.ini'))['provider'], 'bookorbit')

    def test_debug_flag_precedence(self) -> None:
        # Suppress file creation; this test only checks environment flag resolution.
        with patch('bookbeacon.providers.api_debug.logging.getLogger') as logger:
            logger.return_value.handlers = [object()]
            for env, enabled in (
                ({}, False),
                ({'BOOKORBIT_RPC_API_DEBUG': '1'}, True),
                ({'BOOKBEACON_API_DEBUG': '1'}, True),
                ({'BOOKORBIT_RPC_API_DEBUG': '1', 'BOOKBEACON_API_DEBUG': '0'}, False),
            ):
                with self.subTest(env=env), patch.dict('os.environ', env, clear=True):
                    self.assertEqual(APITracer().enabled, enabled)

    def test_application_identity(self) -> None:
        self.assertEqual(REPOSITORY, 'Bennobear/bookbeacon')
        self.assertEqual(CLIENT_ID, '1580947006157881416')
        self.assertIn('-m bookbeacon --gui --startup', startup_command())
