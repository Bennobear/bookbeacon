import asyncio
import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

import aiohttp

from bookbeacon.bookorbit import BookOrbitClient, BookOrbitError
from bookbeacon.config import Settings
from bookbeacon.instance import AlreadyRunningError, InstanceLock
from bookbeacon.reading import ReadingActivity, parse_activity, presence_payload
from bookbeacon.service import LOGO_ASSET, RetryBackoff, Status, monitor, reading_payload


class InstanceTests(unittest.TestCase):
    def test_lock_is_exclusive_and_reusable(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'instance.lock'
            with InstanceLock(path):
                with self.assertRaises(AlreadyRunningError), InstanceLock(path):
                    self.fail('Duplicate instance acquired the lock')
            with InstanceLock(path):
                self.assertTrue(path.exists())


class BackoffTests(unittest.TestCase):
    def test_backoff_caps_and_resets(self) -> None:
        retry = RetryBackoff(5)
        for delay in (5, 10, 20, 40, 60, 60):
            retry.failed(100)
            self.assertFalse(retry.ready(100 + delay - 0.1))
            self.assertTrue(retry.ready(100 + delay))
        retry.reset()
        self.assertTrue(retry.ready(0))
        retry.failed(100)
        self.assertEqual(retry.next_attempt, 105)

    def test_long_configured_poll_is_not_shortened(self) -> None:
        retry = RetryBackoff(120)
        retry.failed(100)
        self.assertEqual(retry.next_attempt, 220)


class PageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = Settings('http://localhost:3000', 'test-key', '123')
        self.book = {'id': 42, 'title': 'Book', 'pageCount': 200, 'authors': ['Author']}
        self.progress = {
            'fileId': 92,
            'percentage': 25,
            'pageNumber': 51,
            'updatedAt': '2026-12-13T01:26:51.209Z',
        }

    def state(self, file_format: str, page: object) -> str:
        book = {**self.book, 'files': [{'id': 92, 'format': file_format}]}
        activity = parse_activity(book, {**self.progress, 'pageNumber': page})
        if activity is None:
            self.fail('Expected valid activity')
        return str(presence_payload(activity, self.settings)['state'])

    def test_fixed_layout_page(self) -> None:
        for file_format in ('pdf', 'cbz', 'cbr'):
            self.assertIn('51/200 pages', self.state(file_format, 51))

    def test_epub_uses_estimate(self) -> None:
        self.assertIn('50/200 pages', self.state('epub', 51))

    def test_invalid_or_incompatible_page_uses_estimate(self) -> None:
        for page in (None, 0, -1, 201, 140, True, '51'):
            self.assertIn('50/200 pages', self.state('pdf', page))

    def test_missing_file_match_uses_estimate(self) -> None:
        activity = parse_activity(self.book, self.progress)
        if activity is None:
            self.fail('Expected valid activity')
        self.assertIsNone(activity.page_number)


class MetadataTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.session = aiohttp.ClientSession()
        self.addAsyncCleanup(self.session.close)
        self.settings = Settings('http://localhost:3000', 'test-key', '123')
        self.activity = ReadingActivity(42, 'Book', 'Author', 25, datetime.now(UTC))

    async def test_complete_metadata_skips_detail_request(self) -> None:
        client = BookOrbitClient(self.session, self.settings)
        activity = replace(self.activity, book_url='https://hardcover.app/book/42', page_count=200)
        with patch.object(client, '_get', new_callable=AsyncMock) as get:
            self.assertEqual(await client.enrich_activity(activity), activity)
            get.assert_not_awaited()

    async def test_disabled_metadata_skips_detail_request(self) -> None:
        settings = replace(self.settings, show_book_title=False, show_reading_progress=False)
        client = BookOrbitClient(self.session, settings)
        with patch.object(client, '_get', new_callable=AsyncMock) as get:
            self.assertEqual(await client.enrich_activity(self.activity), self.activity)
            get.assert_not_awaited()

    async def test_unneeded_missing_page_count_skips_detail_request(self) -> None:
        client = BookOrbitClient(self.session, replace(self.settings, show_reading_progress=False))
        activity = replace(self.activity, book_url='https://hardcover.app/book/42')
        with patch.object(client, '_get', new_callable=AsyncMock) as get:
            self.assertEqual(await client.enrich_activity(activity), activity)
            get.assert_not_awaited()

    async def test_missing_metadata_is_fetched_and_cached(self) -> None:
        client = BookOrbitClient(self.session, self.settings)
        with patch.object(client, '_get', new_callable=AsyncMock) as get:
            get.return_value = {'metadata': {'hardcoverId': 42, 'pageCount': 200}}
            result = await client.enrich_activity(self.activity)
            self.assertEqual(result.page_count, 200)
            self.assertEqual(result.book_url, 'https://hardcover.app/book/42')
            self.assertEqual(await client.enrich_activity(self.activity), result)
            get.assert_awaited_once_with('/books/42')

    async def test_optional_failure_has_short_retry_cache(self) -> None:
        client = BookOrbitClient(self.session, self.settings)
        with (
            patch.object(client, '_get', new_callable=AsyncMock) as get,
            patch('bookbeacon.providers.bookorbit.monotonic', side_effect=[100, 110, 131]),
        ):
            get.side_effect = [BookOrbitError('unavailable'), {'pageCount': 200}]
            self.assertEqual(await client.enrich_activity(self.activity), self.activity)
            self.assertEqual(await client.enrich_activity(self.activity), self.activity)
            self.assertEqual((await client.enrich_activity(self.activity)).page_count, 200)
            self.assertEqual(get.await_count, 2)


class CoverPayloadTests(unittest.TestCase):
    def test_resolved_cover_and_privacy(self) -> None:
        settings = Settings('http://localhost:3000', 'test-key', '123', use_openlibrary=True)
        cover = 'https://covers.openlibrary.org/b/id/123-L.jpg?default=false'
        activity = ReadingActivity(42, 'Book', 'Author', 25, datetime.now(UTC), cover_url=cover)
        self.assertEqual(reading_payload(activity, settings)['large_image'], cover)
        for private in (
            replace(settings, show_generic_status=True),
            replace(settings, show_book_cover=False),
            replace(settings, use_openlibrary=False),
        ):
            self.assertEqual(reading_payload(activity, private)['large_image'], LOGO_ASSET)
        missing = replace(activity, cover_url=None, isbn='9780316383110')
        self.assertEqual(reading_payload(missing, settings)['large_image'], LOGO_ASSET)


class MonitorTests(unittest.IsolatedAsyncioTestCase):
    async def test_server_and_discord_recovery_preserve_timer(self) -> None:
        settings = Settings('http://localhost:3000', 'test-key', '123')
        now = datetime.now(UTC)
        activity = ReadingActivity(42, 'Book', 'Author', 25, now - timedelta(seconds=2))
        updated = replace(activity, percentage=26, updated_at=now - timedelta(seconds=1))
        statuses: list[Status] = []
        with (
            patch('bookbeacon.service.create_provider') as server_class,
            patch('bookbeacon.service.DiscordClient') as discord_class,
            patch.object(RetryBackoff, 'ready', return_value=True),
            patch('bookbeacon.service.asyncio.sleep', new_callable=AsyncMock) as sleep,
        ):
            server = server_class.return_value
            server.authenticate = AsyncMock()
            server.reading_activities = AsyncMock(
                side_effect=[[activity], TimeoutError(), [updated], [updated], [updated]]
            )
            server.enrich_activity = AsyncMock(side_effect=lambda item: item)
            discord = discord_class.return_value
            discord.connected = False

            async def connect() -> None:
                discord.connected = True

            async def close() -> None:
                discord.connected = False

            discord.connect = AsyncMock(side_effect=connect)
            discord.close = AsyncMock(side_effect=close)
            discord.publish = AsyncMock(side_effect=[True, OSError(), True, False])
            sleep.side_effect = [None, None, None, None, asyncio.CancelledError()]
            with self.assertRaises(asyncio.CancelledError):
                await monitor(settings, statuses.append)
            payloads = [call.args[0] for call in discord.publish.await_args_list]
            self.assertEqual(len(payloads), 4)
            self.assertEqual(len({payload['start'] for payload in payloads}), 1)
            self.assertEqual(server.authenticate.await_count, 2)
            self.assertIn('Waiting for BookOrbit', [status.message for status in statuses])
            self.assertIn('Waiting for Discord', [status.message for status in statuses])
            self.assertEqual(statuses[-1], Status())
            self.assertEqual(server.reading_activities.await_count, 5)
