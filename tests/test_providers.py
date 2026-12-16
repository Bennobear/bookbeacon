"""Synthetic API contracts; these do not substitute for integration tests."""

import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp

from bookbeacon.config import Settings, load_config, save_config
from bookbeacon.models import MediaType, ReadingActivity
from bookbeacon.provider_catalog import PROVIDERS
from bookbeacon.providers.audiobookshelf import AudiobookshelfProvider
from bookbeacon.providers.base import ProviderError
from bookbeacon.providers.bookorbit import BookOrbitClient
from bookbeacon.providers.calibre import CalibreProvider
from bookbeacon.providers.grimmory import GrimmoryProvider
from bookbeacon.providers.http import HTTPProvider, percentage, segment, timestamp
from bookbeacon.providers.kavita import KavitaProvider
from bookbeacon.providers.komga import KomgaProvider
from bookbeacon.providers.registry import FACTORIES, create_provider


class SettingsTests(unittest.TestCase):
    def test_existing_config_and_credential_isolation(self):
        with TemporaryDirectory() as folder:
            path = str(Path(folder) / 'settings.ini')
            Path(path).write_text(
                '[DEFAULT]\nbookorbit_host=https://books.example.test\nbookorbit_api_key=old-key\n'
            )
            with patch.dict('os.environ', {}, clear=True):
                config = load_config(path)
                original = Settings.from_config(config)
                self.assertEqual(original.provider, 'bookorbit')
                self.assertEqual(original.api_key, 'old-key')
                config['provider'] = 'komga'
                config['komga_host'] = 'https://komga.example.test'
                with self.assertRaises(ValueError):
                    Settings.from_config(config)
                config['komga_api_key'] = 'new-key'
                self.assertEqual(Settings.from_config(config).api_key, 'new-key')
                config['provider'] = 'grimmory'
                config['grimmory_host'] = 'https://grimmory.example.test'
                config['grimmory_username'] = 'reader'
                config['grimmory_password'] = 'password %'
                settings = Settings.from_config(config)
                self.assertEqual(settings.api_key, '')
                self.assertEqual(settings.password, 'password %')
                self.assertNotIn(settings.password, repr(settings))
                save_config(path, config)
                loaded = load_config(path)
                loaded['provider'] = 'bookorbit'
                self.assertEqual(Settings.from_config(loaded), original)

    def test_environment_credentials_are_provider_specific(self):
        with TemporaryDirectory() as folder:
            config = load_config(str(Path(folder) / 'settings.ini'))
            config['provider'] = 'komga'
            config['komga_host'] = 'http://localhost:25600'
            with patch.dict('os.environ', {'BOOKORBIT_API_KEY': 'wrong'}, clear=True):
                with self.assertRaises(ValueError):
                    Settings.from_config(config)
                with patch.dict('os.environ', {'KOMGA_API_KEY': 'correct'}):
                    self.assertEqual(Settings.from_config(config).api_key, 'correct')

    def test_unknown_provider_and_url_credentials_are_rejected(self):
        with TemporaryDirectory() as folder:
            config = load_config(str(Path(folder) / 'settings.ini'))
            config['provider'] = 'unknown'
            with self.assertRaises(ValueError):
                Settings.from_config(config)
            config['provider'] = 'bookorbit'
            config['bookorbit_api_key'] = 'test-key'
            for url in (
                'https://user:pass@host.test',
                'https://host.test?key=secret',
                'https://host.test:99999',
                'file:///books',
                'https://host.test#fragment',
            ):
                config['bookorbit_host'] = url
                with self.subTest(url=url), self.assertRaises(ValueError):
                    Settings.from_config(config)

    def test_explicit_units_and_validation(self):
        self.assertEqual(percentage(0.42, fraction=True), 42)
        self.assertEqual(percentage(0.42), 0.42)
        for value in (True, '42', -1, 101, float('nan'), float('inf')):
            self.assertIsNone(percentage(value))
        self.assertIsNone(timestamp('2026-01-01T10:00:00'))
        self.assertEqual(timestamp('2026-01-01T10:00:00+01:00').hour, 9)
        self.assertEqual(timestamp(1_000_000_000, divisor=1_000_000_000).timestamp(), 1)
        self.assertEqual(segment('a/b'), 'a%2Fb')
        with self.assertRaises(ProviderError):
            segment('..')


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.session = aiohttp.ClientSession()
        self.addAsyncCleanup(self.session.close)
        self.settings = Settings('https://books.example.test', 'test-key', '123')
        self.now = datetime.now(UTC) - timedelta(seconds=1)
        self.iso = self.now.isoformat()
        self.old = (self.now - timedelta(hours=1)).isoformat()

    async def test_registry(self):
        self.assertEqual(set(PROVIDERS), set(FACTORIES))
        self.assertIsInstance(create_provider(self.session, self.settings), BookOrbitClient)
        for provider in PROVIDERS:
            instance = create_provider(self.session, replace(self.settings, provider=provider))
            self.assertTrue(callable(instance.reading_activities))

    async def test_komga_comic_and_stale_progress(self):
        provider = KomgaProvider(self.session, self.settings)
        book = {
            'id': 'comic-id',
            'name': 'Comic',
            'metadata': {'title': 'Comic', 'authors': [{'name': 'Writer', 'role': 'writer'}]},
            'media': {'mediaType': 'application/zip', 'pagesCount': 80},
            'readProgress': {'page': 20, 'readDate': self.iso, 'completed': False},
        }
        stale = {**book, 'id': 'old', 'readProgress': {'page': 5, 'readDate': self.old}}
        finished = {
            **book,
            'id': 'done',
            'readProgress': {'page': 80, 'readDate': self.iso, 'completed': True},
        }
        with patch.object(provider, 'request', new_callable=AsyncMock) as request:
            request.side_effect = [{'id': 'user'}, {'content': [book, stale, finished]}]
            await provider.authenticate()
            result = await provider.reading_activities()
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0].percentage, 25)
            self.assertEqual(result[0].page_number, 20)
            self.assertEqual(result[0].author, 'Writer')
            self.assertEqual(provider.headers['X-API-Key'], 'test-key')
            self.assertEqual(request.await_args.kwargs['method'], 'POST')

    async def test_komga_epub_locator(self):
        provider = KomgaProvider(self.session, self.settings)
        book = {
            'id': 'epub',
            'metadata': {'title': 'Book'},
            'media': {'mediaType': 'application/epub+zip', 'pagesCount': 10},
            'readProgress': {'page': 3, 'readDate': self.iso},
        }
        with patch.object(provider, 'request', new_callable=AsyncMock) as request:
            request.side_effect = [
                {'content': [book]},
                {'locator': {'locations': {'totalProgression': 0.41}}},
            ]
            (result,) = await provider.reading_activities()
            self.assertEqual(result.percentage, 41)
            self.assertIsNone(result.page_number)
            self.assertIsNone(result.page_count)

    async def test_kavita_uses_chapter_timestamp_not_metadata_timestamp(self):
        provider = KavitaProvider(self.session, self.settings)
        series = {'id': 5, 'name': 'Series', 'format': 1, 'latestReadDate': self.iso}
        chapter = {
            'id': 7,
            'titleName': 'Volume 1',
            'pages': 100,
            'pagesRead': 32,
            'lastReadingProgressUtc': self.iso,
            'writers': [{'name': 'Writer'}],
        }
        stale = {
            **chapter,
            'id': 8,
            'lastReadingProgressUtc': self.old,
            'lastModifiedUtc': self.iso,
        }
        with patch.object(provider, 'request', new_callable=AsyncMock) as request:
            request.side_effect = [[series], [{'chapters': [stale, chapter]}]]
            (result,) = await provider.reading_activities()
            self.assertEqual(result.book_id, '5:7')
            self.assertEqual(result.percentage, 32)
            self.assertEqual(result.updated_at, self.now)
            self.assertEqual(result.page_number, 32)

    async def test_kavita_does_not_resurrect_older_chapter_in_same_series(self):
        provider = KavitaProvider(self.session, self.settings)
        series = {'id': 1, 'name': 'Series', 'format': 1, 'latestReadDate': self.iso}
        first = {
            'id': 1,
            'pages': 100,
            'pagesRead': 20,
            'lastReadingProgressUtc': (self.now - timedelta(seconds=1)).isoformat(),
        }
        last = {'id': 2, 'pages': 100, 'pagesRead': 100, 'lastReadingProgressUtc': self.iso}
        with patch.object(provider, 'request', new_callable=AsyncMock) as request:
            request.side_effect = [[series], [{'chapters': [first, last]}]]
            self.assertEqual(await provider.reading_activities(), [])

    async def test_grimmory_login_and_summary(self):
        provider = GrimmoryProvider(
            self.session, replace(self.settings, username='reader', password='test-password')
        )
        book = {
            'id': 1,
            'metadata': {
                'title': 'No Game No Life, Vol. 1',
                'authors': ['Yuu Kamiya'],
                'isbn13': '9780316383110',
            },
            'lastReadTime': self.iso,
            'epubProgress': {'percentage': 10.2},
            'primaryFile': {'bookType': 'EPUB'},
            'readStatus': 'READING',
        }
        with patch.object(provider, 'request', new_callable=AsyncMock) as request:
            request.side_effect = [
                {'accessToken': 'session-token'},
                {'content': [book], 'page': {'totalElements': 1}},
            ]
            await provider.authenticate()
            (result,) = await provider.reading_activities()
            self.assertEqual(provider.headers['Authorization'], 'Bearer session-token')
            self.assertEqual(result.percentage, 10.2)
            self.assertIsNone(result.page_count)
            self.assertEqual(result.author, 'Yuu Kamiya')
            self.assertEqual(result.title, 'No Game No Life, Vol. 1')
            self.assertEqual(result.isbn, '9780316383110')
            self.assertEqual(result.updated_at, self.now)
            self.assertEqual(request.await_args.args[0], '/api/v1/books/page')
            self.assertIn('read_status:READING', request.await_args.kwargs['params']['facet'])

    async def test_grimmory_filters_stale_and_completed_activity(self):
        provider = GrimmoryProvider(self.session, self.settings)
        book = {'id': 1, 'lastReadTime': self.iso, 'readStatus': 'READING'}
        with patch.object(provider, 'request', new_callable=AsyncMock) as request:
            request.return_value = {
                'content': [
                    dict(book, lastReadTime=self.old),
                    dict(book, readStatus='READ'),
                    dict(book, epubProgress={'percentage': 100}),
                    dict(book, primaryFile={'bookType': 'AUDIOBOOK'}),
                ]
            }
            self.assertEqual(await provider.reading_activities(), [])

    async def test_grimmory_missing_progress_is_unknown(self):
        provider = GrimmoryProvider(self.session, self.settings)
        with patch.object(provider, 'request', new_callable=AsyncMock) as request:
            request.return_value = {'content': [{'id': 1, 'lastReadTime': self.iso}]}
            (result,) = await provider.reading_activities()
            self.assertIsNone(result.percentage)

    async def test_grimmory_rejects_missing_token(self):
        provider = GrimmoryProvider(self.session, self.settings)
        with patch.object(provider, 'request', new_callable=AsyncMock, return_value={}):
            with self.assertRaises(ProviderError):
                await provider.authenticate()

    async def test_calibre_nanosecond_timestamp_and_library_identity(self):
        provider = CalibreProvider(
            self.session, replace(self.settings, username='reader', password='test-password')
        )
        data = {
            'username': 'reader',
            'recently_read_by_user': [
                {
                    'library_id': 'Library A',
                    'book_id': 3,
                    'epoch': int(self.now.timestamp() * 1_000_000_000),
                    'pos_frac': 0.42,
                }
            ],
        }
        with patch.object(provider, 'request', new_callable=AsyncMock) as request:
            request.side_effect = [
                data,
                data,
                {
                    'title': 'Calibre Book',
                    'authors': ['Author'],
                    'identifiers': {'isbn': '1234567890123'},
                },
            ]
            await provider.authenticate()
            (result,) = await provider.reading_activities()
            self.assertEqual(result.book_id, 'Library A:3')
            self.assertEqual(result.percentage, 42)
            self.assertAlmostEqual(result.updated_at.timestamp(), self.now.timestamp(), places=5)
            self.assertEqual(request.await_args.args[0], '/ajax/book/3/Library%20A')
            self.assertEqual(provider.auth.login, 'reader')

    async def test_calibre_requires_user(self):
        provider = CalibreProvider(self.session, self.settings)
        with patch.object(
            provider, 'request', new_callable=AsyncMock, return_value={'username': ''}
        ):
            with self.assertRaises(ProviderError):
                await provider.reading_activities()

    async def test_audiobookshelf_fraction_and_millisecond_timestamp(self):
        provider = AudiobookshelfProvider(self.session, self.settings)
        progress = {
            'libraryItemId': 'item',
            'progress': 0.5,
            'lastUpdate': int(self.now.timestamp() * 1000),
            'currentTime': 3600,
            'duration': 7200,
            'isFinished': False,
        }
        with patch.object(provider, 'request', new_callable=AsyncMock) as request:
            request.side_effect = [
                {'mediaProgress': [progress]},
                {
                    'media': {
                        'metadata': {
                            'title': 'Audio',
                            'authorName': 'Author',
                            'asin': 'B08G9PRS1K',
                        }
                    }
                },
            ]
            (result,) = await provider.reading_activities()
            self.assertEqual(result.media_type, MediaType.AUDIOBOOK)
            self.assertEqual(result.percentage, 50)
            self.assertEqual(result.position_seconds, 3600)
            self.assertEqual(result.asin, 'B08G9PRS1K')
            self.assertAlmostEqual(result.updated_at.timestamp(), self.now.timestamp(), places=2)

    async def test_audiobookshelf_mixed_media_is_conservative(self):
        provider = AudiobookshelfProvider(self.session, self.settings)
        self.assertIsNone(provider._mode('mixed', 50, 20, self.now))
        updated = self.now + timedelta(milliseconds=100)
        self.assertEqual(provider._mode('mixed', 50, 21, updated), MediaType.BOOK)
        self.assertEqual(provider._mode('mixed', 50, 21, updated), MediaType.BOOK)
        self.assertEqual(
            provider._mode('mixed', 51, 21, updated + timedelta(seconds=1)), MediaType.AUDIOBOOK
        )

    async def test_audiobookshelf_metadata_cache(self):
        provider = AudiobookshelfProvider(self.session, self.settings)
        with patch.object(
            provider, 'request', new_callable=AsyncMock, return_value={'media': {}}
        ) as request:
            self.assertEqual(await provider.cached_object('/api/items/test'), {'media': {}})
            self.assertEqual(await provider.cached_object('/api/items/test'), {'media': {}})
            request.assert_awaited_once()

    @patch.dict('os.environ', {'BOOKBEACON_API_DEBUG': '0'})
    async def test_http_failure_does_not_disclose_response_or_token(self):
        session = MagicMock()
        response = session.request.return_value.__aenter__.return_value
        response.status = 401
        provider = HTTPProvider(session, self.settings)
        with self.assertRaises(ProviderError) as error:
            await provider.request('/test')
        self.assertEqual(error.exception.status, 401)
        self.assertNotIn('test-key', str(error.exception))
        self.assertFalse(session.request.call_args.kwargs['allow_redirects'])
        response.json.assert_not_called()

    async def test_http_bad_schema_is_not_no_activity(self):
        provider = KomgaProvider(self.session, self.settings)
        with patch.object(
            provider, 'request', new_callable=AsyncMock, return_value={'unexpected': []}
        ):
            with self.assertRaises(ProviderError):
                await provider.reading_activities()
