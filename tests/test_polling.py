"""Count actual provider calls at the transport boundary, without external services."""

import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

from bookbeacon.config import Settings
from bookbeacon.providers.audiobookshelf import AudiobookshelfProvider
from bookbeacon.providers.base import ProviderError
from bookbeacon.providers.bookorbit import BookOrbitClient, BookOrbitError
from bookbeacon.providers.calibre import CalibreProvider
from bookbeacon.providers.grimmory import GrimmoryProvider
from bookbeacon.providers.kavita import KavitaProvider
from bookbeacon.providers.komga import KomgaProvider
from bookbeacon.reading import select_recent


class PollingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.session = MagicMock()
        self.settings = Settings('http://localhost', 'fixture', '123')
        self.now = datetime.now(UTC) - timedelta(seconds=1)
        self.iso = self.now.isoformat()
        self.older = (self.now - timedelta(seconds=10)).isoformat()
        self.stale = (self.now - timedelta(hours=2)).isoformat()
        self.shelf = [{'id': i} for i in range(1, 21)]
        self.progress = {1: self.iso}
        self.client = BookOrbitClient(self.session, self.settings)
        self.client._get = AsyncMock(side_effect=self.get)

    async def get(self, path):
        if path.startswith('/dashboard/'):
            limit = int(path.split('limit=')[1])
            return {'books': self.shelf[:limit]}
        if path == '/auth/me':
            return {}
        key = int(path.split('/')[2])
        value = self.progress.get(key, self.stale)
        if isinstance(value, Exception):
            raise value
        return [{'updatedAt': value, 'percentage': 12}]

    async def poll(self, count):
        self.client._get.reset_mock()
        rows = await self.client.reading_activities()
        self.assertEqual(self.client._get.await_count, count)
        return select_recent(rows, datetime.now(UTC), 300)

    async def test_bookorbit_six_polls_and_switch(self):
        for _ in range(6):
            self.assertEqual((await self.poll(2)).book_id, 1)
            self.assertEqual(
                self.client._get.await_args_list[0].args[0],
                '/dashboard/scrollers/continue-reading?limit=1',
            )
        self.shelf.reverse()
        self.progress[20] = self.iso
        self.assertEqual((await self.poll(2)).book_id, 20)

    async def test_bookorbit_idle_and_empty(self):
        self.progress.clear()
        self.assertIsNone(await self.poll(2))
        self.shelf.clear()
        self.assertIsNone(await self.poll(1))

    async def test_bookorbit_fallback_skips_duplicates_and_completed_rows(self):
        self.client._get.side_effect = [
            {'books': [{'id': 1}]},
            [{'percentage': 100, 'updatedAt': self.iso}],
            {'books': [{'id': 1}, {'id': 1}, {'id': 2}]},
            [
                {'percentage': 50, 'updatedAt': self.older},
                {'percentage': 70, 'updatedAt': self.iso},
            ],
        ]
        result = await self.poll(4)
        self.assertEqual(result.book_id, 2)
        self.assertEqual(result.percentage, 70)
        self.assertEqual(
            self.client._get.await_args_list[2].args[0],
            '/dashboard/scrollers/continue-reading?limit=5',
        )

    async def test_bookorbit_deleted_book_and_auth_errors(self):
        self.progress[1] = BookOrbitError('deleted', status=404)
        self.progress[2] = self.iso
        self.assertEqual((await self.poll(4)).book_id, 2)
        self.progress[1] = BookOrbitError('unauthorized', status=401)
        self.client._get.reset_mock()
        with self.assertRaises(BookOrbitError):
            await self.client.reading_activities()
        self.assertEqual(self.client._get.await_count, 2)

    async def test_bookorbit_invalid_progress_is_bounded(self):
        self.progress = {i: 'bad-date' for i in range(1, 21)}
        self.assertIsNone(await self.poll(7))

    async def test_kavita_one_series_and_auth_reuse(self):
        provider = KavitaProvider(self.session, self.settings)
        deck = [{'id': 1, 'latestReadDate': self.iso}]
        volumes = [{'chapters': [{'id': 4, 'lastReadingProgressUtc': self.iso}]}]
        provider.request = AsyncMock(side_effect=[deck, volumes, []])
        await provider.authenticate()
        (item,) = await provider.reading_activities()
        self.assertEqual(item.book_id, '1:4')
        self.assertEqual(provider.request.await_count, 2)
        self.assertEqual(provider.request.await_args_list[0].kwargs['params']['pageSize'], 1)
        self.assertEqual(await provider.reading_activities(), [])
        self.assertEqual(provider.request.await_count, 3)

    async def test_kavita_missing_chapters_try_next_series(self):
        provider = KavitaProvider(self.session, self.settings)
        deck = [{'id': 1}, {'id': 2}]
        volumes = [{'chapters': [{'id': 4, 'lastReadingProgressUtc': self.iso}]}]
        provider.request = AsyncMock(side_effect=[deck[:1], [], deck, volumes])
        (item,) = await provider.reading_activities()
        self.assertEqual(item.book_id, '2:4')
        self.assertEqual(provider.request.await_count, 4)
        self.assertEqual(provider.request.await_args_list[2].kwargs['params']['pageSize'], 5)

    async def test_kavita_idle_series_skips_volumes(self):
        provider = KavitaProvider(self.session, self.settings)
        provider.request = AsyncMock(return_value=[{'id': 1, 'latestReadDate': self.stale}])
        self.assertEqual(await provider.reading_activities(), [])
        provider.request.assert_awaited_once()

    async def test_abs_progress_endpoint_and_legacy_fallback(self):
        provider = AudiobookshelfProvider(self.session, self.settings)
        empty = {'mediaProgress': []}
        provider.request = AsyncMock(
            side_effect=[ProviderError('absent', status=404), empty, empty]
        )
        await provider.authenticate()
        for _ in range(2):
            self.assertEqual(await provider.reading_activities(), [])
        self.assertEqual(
            [x.args[0] for x in provider.request.await_args_list],
            ['/api/me/progress', '/api/me', '/api/me'],
        )

    async def test_abs_unauthorized_does_not_retry(self):
        provider = AudiobookshelfProvider(self.session, self.settings)
        provider.request = AsyncMock(side_effect=ProviderError('unauthorized', status=401))
        with self.assertRaises(ProviderError):
            await provider.authenticate()
        provider.request.assert_awaited_once_with('/api/me/progress')

    async def test_calibre_only_newest_details_and_one_shot_auth(self):
        provider = CalibreProvider(self.session, self.settings)
        data = {
            'username': 'fixture',
            'recently_read_by_user': [
                {
                    'book_id': key,
                    'library_id': 'lib',
                    'epoch': int((self.now.timestamp() - age) * 1e9),
                }
                for key, age in ((1, 9), (2, 0))
            ],
        }
        provider.request = AsyncMock(
            side_effect=[
                data,
                {'title': 'newest'},
                {'username': 'fixture', 'recently_read_by_user': []},
            ]
        )
        await provider.authenticate()
        (item,) = await provider.reading_activities()
        self.assertEqual(item.book_id, 'lib:2')
        self.assertEqual(provider.request.await_count, 2)
        self.assertEqual(await provider.reading_activities(), [])
        self.assertEqual(provider.request.await_count, 3)

    async def test_abs_observes_secondary_mixed_item_without_fetching_it(self):
        provider = AudiobookshelfProvider(self.session, self.settings)
        now = int(self.now.timestamp() * 1000)
        mixed = {
            'libraryItemId': 'mixed',
            'progress': 0.1,
            'ebookProgress': 0.2,
            'lastUpdate': now - 8000,
        }
        first = {'libraryItemId': 'first', 'progress': 0.3, 'lastUpdate': now}
        second = dict(mixed, ebookProgress=0.4, lastUpdate=now + 100)
        provider.request = AsyncMock(
            side_effect=[
                {'mediaProgress': [mixed, first]},
                {},
                {'mediaProgress': [first, second]},
                {},
            ]
        )
        await provider.authenticate()
        for key in ('first', 'mixed'):
            (item,) = await provider.reading_activities()
            self.assertTrue(item.book_id.startswith(key + ':'))
        self.assertEqual(item.percentage, 40)
        self.assertEqual(provider.request.await_count, 4)

    async def test_abs_skips_older_metadata(self):
        provider = AudiobookshelfProvider(self.session, self.settings)
        provider.request = AsyncMock(
            side_effect=[
                {
                    'mediaProgress': [
                        {
                            'libraryItemId': key,
                            'progress': 0.2,
                            'lastUpdate': int((self.now.timestamp() - age) * 1000),
                        }
                        for key, age in (('old', 12), ('new', 0))
                    ]
                },
                {},
            ]
        )
        (item,) = await provider.reading_activities()
        self.assertTrue(item.book_id.startswith('new:'))
        self.assertEqual(provider.request.await_count, 2)

    async def test_komga_only_newest_epub_locator(self):
        provider = KomgaProvider(self.session, self.settings)
        books = [
            {
                'id': key,
                'readProgress': {'readDate': date},
                'media': {'mediaType': 'application/epub+zip'},
            }
            for key, date in (('older', self.older), ('new', self.iso))
        ]
        provider.request = AsyncMock(side_effect=[{'content': books}, {}])
        (item,) = await provider.reading_activities()
        self.assertEqual(item.book_id, 'new')
        self.assertEqual(provider.request.await_count, 2)
        self.assertEqual(provider.request.await_args_list[0].kwargs['params']['size'], 1)

    async def test_grimmory_widens_page_when_first_finished(self):
        provider = GrimmoryProvider(self.session, self.settings)
        books = [
            {'id': i, 'lastReadTime': self.iso, 'epubProgress': {'percentage': 100}}
            for i in range(1, 6)
        ]
        provider.request = AsyncMock(
            side_effect=[
                {'content': books[:1]},
                {'content': books + [{'id': 6, 'lastReadTime': self.older}]},
            ]
        )
        (item,) = await provider.reading_activities()
        self.assertEqual(item.book_id, 6)
        self.assertEqual(
            [call.kwargs['params']['size'] for call in provider.request.await_args_list], [1, 48]
        )

    async def test_stale_page_does_not_trigger_extra_calls(self):
        provider = KomgaProvider(self.session, self.settings)
        provider.request = AsyncMock(
            return_value={
                'content': [
                    {'id': str(i), 'readProgress': {'readDate': self.stale}} for i in range(1)
                ]
            }
        )
        self.assertEqual(await provider.reading_activities(), [])
        provider.request.assert_awaited_once()

    async def test_komga_completed_locator_fallback(self):
        provider = KomgaProvider(self.session, self.settings)
        epub = {
            'id': 'one',
            'readProgress': {'readDate': self.iso},
            'media': {'mediaType': 'application/epub+zip'},
        }
        comic = {'id': 'two', 'readProgress': {'readDate': self.older, 'page': 2}}
        provider.request = AsyncMock(
            side_effect=[
                {'content': [epub]},
                {'locator': {'locations': {'totalProgression': 1}}},
                {'content': [epub, comic]},
            ]
        )
        (item,) = await provider.reading_activities()
        self.assertEqual(item.book_id, 'two')
        self.assertEqual(provider.request.await_count, 3)
        self.assertEqual(provider.request.await_args.kwargs['params']['size'], 50)

    async def test_grimmory_empty_shelf(self):
        provider = GrimmoryProvider(self.session, self.settings)
        provider.request = AsyncMock(return_value={'content': []})
        self.assertEqual(await provider.reading_activities(), [])
        provider.request.assert_awaited_once()
        self.assertEqual(provider.request.await_args.kwargs['params']['size'], 1)
