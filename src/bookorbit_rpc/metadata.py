"""Shared, optional metadata enrichment using Open Library."""

import logging
import re
from collections import OrderedDict
from dataclasses import dataclass, replace
from time import monotonic
from urllib.parse import urlsplit

import aiohttp

from .config import Settings
from .models import ReadingActivity

logger = logging.getLogger('RPC')

OPEN_LIBRARY_API = 'https://openlibrary.org/api/books'

CACHE_TTL = 86400
EMPTY_CACHE_TTL = 3600
ERROR_CACHE_TTL = 300
MAX_CACHE_SIZE = 256


@dataclass(frozen=True)
class BookMetadata:
    book_url: str | None = None
    page_count: int | None = None


@dataclass(frozen=True)
class CacheEntry:
    metadata: BookMetadata
    expires_at: float


def normalize_isbn(value: str) -> str | None:
    isbn = re.sub(r'[\s-]', '', value).upper()
    if re.fullmatch(r'(?:[0-9]{9}[0-9X]|[0-9]{13})', isbn):
        return isbn
    return None


def parse_metadata(value: object) -> BookMetadata:
    if not isinstance(value, dict):
        return BookMetadata()

    page_count = value.get('number_of_pages')
    if not isinstance(page_count, int) or isinstance(page_count, bool) or page_count <= 0:
        page_count = None

    book_url = value.get('url')
    if isinstance(book_url, str):
        try:
            url = urlsplit(book_url)
            if (
                url.scheme not in ('http', 'https')
                or url.netloc != 'openlibrary.org'
                or not url.path.startswith('/books/')
            ):
                book_url = None
            else:
                book_url = f'https://openlibrary.org{url.path}'
        except ValueError:
            book_url = None
    else:
        book_url = None

    return BookMetadata(
        book_url=book_url,
        page_count=page_count,
    )


class MetadataResolver:
    def __init__(self, session: aiohttp.ClientSession) -> None:
        self.session = session
        self._cache: OrderedDict[str, CacheEntry] = OrderedDict()

    async def lookup(self, isbn: str) -> BookMetadata:
        now = monotonic()
        entry = self._cache.get(isbn)

        if entry is not None and entry.expires_at > now:
            self._cache.move_to_end(isbn)
            return entry.metadata

        metadata = BookMetadata()
        ttl = ERROR_CACHE_TTL
        key = f'ISBN:{isbn}'

        try:
            async with self.session.get(
                OPEN_LIBRARY_API,
                params={
                    'bibkeys': key,
                    'jscmd': 'data',
                    'format': 'json',
                },
                headers={
                    'Accept': 'application/json',
                    'User-Agent': 'BookOrbit-RPC',
                },
                timeout=aiohttp.ClientTimeout(total=3),
                allow_redirects=False,
            ) as response:
                response.raise_for_status()
                result = await response.json()

                if isinstance(result, dict):
                    metadata = parse_metadata(result.get(key))
                    ttl = (
                        CACHE_TTL if metadata.book_url and metadata.page_count else EMPTY_CACHE_TTL
                    )

        except (aiohttp.ClientError, TimeoutError, ValueError) as exc:
            logger.debug(
                'Open Library lookup failed (%s)',
                type(exc).__name__,
            )

        self._cache[isbn] = CacheEntry(
            metadata=metadata,
            expires_at=monotonic() + ttl,
        )
        self._cache.move_to_end(isbn)

        while len(self._cache) > MAX_CACHE_SIZE:
            self._cache.popitem(last=False)

        return metadata

    async def enrich_activity(
        self,
        activity: ReadingActivity,
        settings: Settings,
    ) -> ReadingActivity:
        if not settings.use_openlibrary or settings.show_generic_status:
            return activity

        needs_url = settings.show_book_title and not activity.book_url

        needs_pages = (
            settings.show_reading_progress
            and not activity.listening
            and activity.progress_unit in (None, 'pages')
            and activity.percentage is not None
            and not activity.page_count
        )

        if not needs_url and not needs_pages:
            return activity

        isbn = normalize_isbn(activity.isbn)
        if isbn is None:
            return activity

        metadata = await self.lookup(isbn)

        return replace(
            activity,
            book_url=(metadata.book_url if needs_url else activity.book_url),
            page_count=(metadata.page_count if needs_pages else activity.page_count),
            page_number=(None if needs_pages and metadata.page_count else activity.page_number),
        )
