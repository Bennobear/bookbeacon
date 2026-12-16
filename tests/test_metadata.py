"""Public metadata resolution, privacy and fallback regression checks."""

import unittest
from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp

from bookbeacon.config import Settings
from bookbeacon.metadata import (
    AUDNEXUS_API,
    OPEN_LIBRARY_API,
    OPEN_LIBRARY_SEARCH,
    BookMetadata,
    MetadataResolver,
    normalize_asin,
    normalize_isbn,
    parse_audiobook,
    parse_metadata,
    parse_search,
)
from bookbeacon.models import MediaType, ReadingActivity

ISBN = '9780316383110'
ASIN = 'B08G9PRS1K'
BOOK_URL = 'https://openlibrary.org/books/OL123M'
COVER = 'https://covers.openlibrary.org/b/id/123-L.jpg?default=false'
AUDIO_COVER = 'https://m.media-amazon.com/images/I/test.jpg'
EDITION = {
    'url': 'http://openlibrary.org/books/OL123M',
    'number_of_pages': 240,
    'cover': {'large': 'http://covers.openlibrary.org/b/id/123-L.jpg'},
}
WORK = {
    'key': '/works/OL123W',
    'title': 'No Game No Life, Vol. 1',
    'author_name': ['Yuu Kamiya'],
    'cover_i': 123,
    'number_of_pages_median': 999,
}


class ParsingTests(unittest.TestCase):
    def test_isbn_normalization(self) -> None:
        for value in (ISBN, '978-0-316-38311-0', '0-316-38311-2'):
            self.assertEqual(normalize_isbn(value), ISBN)
        self.assertEqual(normalize_isbn('0-8044-2957-x'), '9780804429573')
        for value in ('', '1234567890123', '9780316383111', '0316383113', 'abc'):
            self.assertIsNone(normalize_isbn(value))

    def test_asin_validation(self) -> None:
        self.assertEqual(normalize_asin(' b08g9prs1k '), ASIN)
        self.assertIsNone(normalize_asin('../private'))

    def test_edition_metadata_and_url_validation(self) -> None:
        self.assertEqual(parse_metadata(EDITION), BookMetadata(BOOK_URL, 240, COVER))
        invalid = {
            'url': 'https://openlibrary.org@localhost/books/OL123M',
            'number_of_pages': True,
            'cover': {'large': 'https://localhost/private.jpg'},
        }
        self.assertEqual(parse_metadata(invalid), BookMetadata())

    def test_search_rejects_wrong_volume_author_and_ambiguity(self) -> None:
        title, author = WORK['title'], 'Yuu Kamiya'
        self.assertEqual(parse_search({'docs': [WORK]}, title, author).cover_url, COVER)
        self.assertIsNone(parse_search({'docs': [WORK]}, title, author).page_count)
        self.assertEqual(
            parse_search({'docs': [WORK]}, 'No Game No Life, Vol. 2', author), BookMetadata()
        )
        self.assertEqual(parse_search({'docs': [WORK]}, title, 'Different author'), BookMetadata())
        self.assertEqual(
            parse_search({'docs': [WORK, {**WORK, 'key': '/works/OL456W'}]}, title, author),
            BookMetadata(),
        )
        self.assertEqual(
            parse_search({'docs': [WORK], 'numFound': 21}, title, author), BookMetadata()
        )

    def test_audiobook_requires_matching_asin_and_public_cover(self) -> None:
        self.assertEqual(
            parse_audiobook({'asin': ASIN, 'image': AUDIO_COVER}, ASIN),
            BookMetadata(book_url=f'https://www.audible.com/pd/{ASIN}', cover_url=AUDIO_COVER),
        )
        self.assertEqual(
            parse_audiobook({'asin': 'OTHER', 'image': AUDIO_COVER}, ASIN), BookMetadata()
        )
        self.assertIsNone(
            parse_audiobook({'asin': ASIN, 'image': 'http://127.0.0.1/secret'}, ASIN).cover_url
        )


class ResolverTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.session = aiohttp.ClientSession()
        self.addAsyncCleanup(self.session.close)
        self.resolver = MetadataResolver(self.session)
        self.settings = Settings('http://localhost:3000', 'secret', '123', use_openlibrary=True)
        self.activity = ReadingActivity(
            1, 'No Game No Life, Vol. 1', 'Yuu Kamiya', 25, datetime.now(UTC), isbn=ISBN
        )

    async def test_isbn_enrichment_and_cache(self) -> None:
        with patch.object(
            self.resolver, '_fetch', new_callable=AsyncMock, return_value={f'ISBN:{ISBN}': EDITION}
        ) as fetch:
            result = await self.resolver.enrich_activity(self.activity, self.settings)
            self.assertEqual(
                (result.book_url, result.page_count, result.cover_url), (BOOK_URL, 240, COVER)
            )
            alternate = replace(self.activity, isbn='0316383112')
            self.assertEqual(
                (await self.resolver.enrich_activity(alternate, self.settings)).cover_url, COVER
            )
            fetch.assert_awaited_once()
            self.assertEqual(fetch.call_args.args[0], OPEN_LIBRARY_API)
            self.assertIn('ISBN:0316383112', fetch.call_args.args[1]['bibkeys'])

    async def test_preserve_provider_metadata_and_progress(self) -> None:
        existing = replace(
            self.activity, book_url='https://hardcover.app/book/42', page_count=300, page_number=75
        )
        with patch.object(
            self.resolver, '_fetch', new_callable=AsyncMock, return_value={f'ISBN:{ISBN}': EDITION}
        ):
            result = await self.resolver.enrich_activity(existing, self.settings)
        self.assertEqual(result, replace(existing, cover_url=COVER))

    async def test_privacy_and_disabled_fallback(self) -> None:
        missing = replace(self.activity, isbn='', asin=ASIN)
        with patch.object(self.resolver, '_fetch', new_callable=AsyncMock) as fetch:
            for activity, settings in (
                (
                    self.activity,
                    replace(self.settings, use_openlibrary=False, use_metadata_fallback=True),
                ),
                (
                    self.activity,
                    replace(self.settings, show_generic_status=True, use_metadata_fallback=True),
                ),
                (missing, self.settings),
                (missing, replace(self.settings, show_author=False, use_metadata_fallback=True)),
                (
                    replace(self.activity, media_type=MediaType.PODCAST),
                    replace(self.settings, use_metadata_fallback=True),
                ),
                (
                    self.activity,
                    replace(
                        self.settings,
                        show_book_title=False,
                        show_book_cover=False,
                        show_reading_progress=False,
                    ),
                ),
            ):
                self.assertEqual(await self.resolver.enrich_activity(activity, settings), activity)
            fetch.assert_not_awaited()

    async def test_asin_and_audio_progress(self) -> None:
        audio = replace(
            self.activity,
            isbn='',
            asin=ASIN,
            media_type=MediaType.AUDIOBOOK,
            position_seconds=100,
            duration_seconds=400,
        )
        with patch.object(
            self.resolver,
            '_fetch',
            new_callable=AsyncMock,
            return_value={'asin': ASIN, 'image': AUDIO_COVER},
        ) as fetch:
            result = await self.resolver.enrich_activity(
                audio, replace(self.settings, use_metadata_fallback=True)
            )
            fetch.assert_awaited_once_with(f'{AUDNEXUS_API}/{ASIN}', None)
        self.assertEqual(
            result,
            replace(audio, book_url=f'https://www.audible.com/pd/{ASIN}', cover_url=AUDIO_COVER),
        )

    async def test_title_author_fallback_never_sets_pages(self) -> None:
        activity = replace(self.activity, isbn='')
        with patch.object(
            self.resolver, '_fetch', new_callable=AsyncMock, return_value={'docs': [WORK]}
        ) as fetch:
            result = await self.resolver.enrich_activity(
                activity, replace(self.settings, use_metadata_fallback=True)
            )
            self.assertEqual(fetch.call_args.args[0], OPEN_LIBRARY_SEARCH)
        self.assertEqual(result.cover_url, COVER)
        self.assertEqual(result.book_url, 'https://openlibrary.org/works/OL123W')
        self.assertIsNone(result.page_count)

    async def test_failed_lookups_cached_and_expire(self) -> None:
        with (
            patch.object(
                self.resolver,
                '_fetch',
                new_callable=AsyncMock,
                side_effect=[TimeoutError(), {f'ISBN:{ISBN}': EDITION}],
            ) as fetch,
            patch('bookbeacon.metadata.monotonic', return_value=100) as clock,
        ):
            self.assertEqual(await self.resolver.lookup(ISBN), BookMetadata())
            self.assertEqual(await self.resolver.lookup(ISBN), BookMetadata())
            fetch.assert_awaited_once()
            clock.return_value = 401
            self.assertEqual((await self.resolver.lookup(ISBN)).cover_url, COVER)
            self.assertEqual(fetch.await_count, 2)

    async def test_no_page_estimates_for_chapter_or_audio(self) -> None:
        for activity in (
            replace(self.activity, progress_unit='chapters'),
            replace(self.activity, media_type=MediaType.AUDIOBOOK),
        ):
            with patch.object(
                self.resolver,
                '_fetch',
                new_callable=AsyncMock,
                return_value={f'ISBN:{ISBN}': EDITION},
            ):
                self.assertIsNone(
                    (await self.resolver.enrich_activity(activity, self.settings)).page_count
                )

    async def test_transport_no_credentials_redirects_or_unbounded_wait(self) -> None:
        session = MagicMock()
        response = session.get.return_value.__aenter__.return_value
        response.status = 200
        response.json = AsyncMock(return_value={f'ISBN:{ISBN}': EDITION})
        resolver = MetadataResolver(session)
        self.assertEqual((await resolver.lookup(ISBN)).cover_url, COVER)
        args, kwargs = session.get.call_args
        self.assertEqual(args[0], OPEN_LIBRARY_API)
        self.assertFalse(kwargs['allow_redirects'])
        self.assertEqual(kwargs['timeout'].total, 3)
        self.assertNotIn('Authorization', kwargs['headers'])

    async def test_empty_cache_and_limit(self) -> None:
        with patch.object(
            self.resolver, '_fetch', new_callable=AsyncMock, return_value={}
        ) as fetch:
            await self.resolver.lookup(ISBN)
            await self.resolver.lookup(ISBN)
            fetch.assert_awaited_once()
            with patch('bookbeacon.metadata.MAX_CACHE_SIZE', 2):
                await self.resolver.search('Book A', 'Author')
                await self.resolver.search('Book B', 'Author')
                self.assertEqual(len(self.resolver._cache), 2)
                await self.resolver.lookup(ISBN)
                self.assertEqual(fetch.await_count, 4)

    async def test_missing_isbn_result_falls_back_to_title_author(self) -> None:
        settings = replace(self.settings, use_metadata_fallback=True)
        with patch.object(
            self.resolver,
            '_fetch',
            new_callable=AsyncMock,
            side_effect=[{}, {'docs': [WORK]}],
        ) as fetch:
            result = await self.resolver.enrich_activity(self.activity, settings)
        self.assertEqual(result.cover_url, COVER)
        self.assertEqual(result.book_url, 'https://openlibrary.org/works/OL123W')
        self.assertIsNone(result.page_count)
        self.assertEqual(
            [call.args[0] for call in fetch.await_args_list],
            [OPEN_LIBRARY_API, OPEN_LIBRARY_SEARCH],
        )
        params = fetch.await_args_list[1].args[1]
        self.assertEqual(params['title'], self.activity.title)
        self.assertEqual(params['author'], self.activity.author)

    async def test_partial_isbn_result_fills_only_missing_cover(self) -> None:
        settings = replace(self.settings, use_metadata_fallback=True)
        edition = {key: value for key, value in EDITION.items() if key != 'cover'}
        with patch.object(
            self.resolver,
            '_fetch',
            new_callable=AsyncMock,
            side_effect=[{f'ISBN:{ISBN}': edition}, {'docs': [WORK]}],
        ) as fetch:
            result = await self.resolver.enrich_activity(self.activity, settings)
        self.assertEqual(
            result, replace(self.activity, book_url=BOOK_URL, page_count=240, cover_url=COVER)
        )
        self.assertEqual(
            [call.args[0] for call in fetch.await_args_list],
            [OPEN_LIBRARY_API, OPEN_LIBRARY_SEARCH],
        )

    async def test_complete_isbn_result_skips_additional_lookup(self) -> None:
        settings = replace(self.settings, use_metadata_fallback=True)
        with patch.object(
            self.resolver,
            '_fetch',
            new_callable=AsyncMock,
            return_value={f'ISBN:{ISBN}': EDITION},
        ) as fetch:
            result = await self.resolver.enrich_activity(self.activity, settings)
        self.assertEqual(
            result, replace(self.activity, book_url=BOOK_URL, page_count=240, cover_url=COVER)
        )
        fetch.assert_awaited_once()
        self.assertEqual(fetch.await_args.args[0], OPEN_LIBRARY_API)

    async def test_audnexus_failure_falls_back_to_title_author(self) -> None:
        settings = replace(self.settings, use_metadata_fallback=True)
        audio = replace(self.activity, isbn='', asin=ASIN, media_type=MediaType.AUDIOBOOK)
        with patch.object(
            self.resolver,
            '_fetch',
            new_callable=AsyncMock,
            side_effect=[TimeoutError(), {'docs': [WORK]}],
        ) as fetch:
            result = await self.resolver.enrich_activity(audio, settings)
        self.assertEqual(
            result, replace(audio, book_url='https://openlibrary.org/works/OL123W', cover_url=COVER)
        )
        self.assertEqual(
            [call.args[0] for call in fetch.await_args_list],
            [f'{AUDNEXUS_API}/{ASIN}', OPEN_LIBRARY_SEARCH],
        )

    async def test_all_lookups_fail_uses_default_artwork(self) -> None:
        from bookbeacon.service import LOGO_ASSET, reading_payload

        settings = replace(self.settings, use_metadata_fallback=True)
        audio = replace(self.activity, asin=ASIN, media_type=MediaType.AUDIOBOOK)
        with patch.object(
            self.resolver,
            '_fetch',
            new_callable=AsyncMock,
            side_effect=[{}, TimeoutError(), {'docs': []}],
        ) as fetch:
            result = await self.resolver.enrich_activity(audio, settings)
        self.assertEqual(result, audio)
        self.assertEqual(
            [call.args[0] for call in fetch.await_args_list],
            [OPEN_LIBRARY_API, f'{AUDNEXUS_API}/{ASIN}', OPEN_LIBRARY_SEARCH],
        )
        payload = reading_payload(result, settings)
        self.assertEqual(payload['large_image'], LOGO_ASSET)
        self.assertNotIn('details_url', payload)
