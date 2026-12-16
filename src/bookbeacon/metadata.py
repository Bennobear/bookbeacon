"""Optional public metadata enrichment, shared by all reading providers."""

import asyncio
import logging
import re
import unicodedata
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, replace
from time import monotonic
from urllib.parse import urlsplit

import aiohttp

from .config import Settings
from .models import MediaType, ReadingActivity

logger = logging.getLogger('RPC')
OPEN_LIBRARY_API = 'https://openlibrary.org/api/books'
OPEN_LIBRARY_SEARCH = 'https://openlibrary.org/search.json'
AUDNEXUS_API = 'https://api.audnex.us/books'
CACHE_TTL = 86400
EMPTY_CACHE_TTL = 3600
ERROR_CACHE_TTL = 300
MAX_CACHE_SIZE = 256


@dataclass(frozen=True)
class BookMetadata:
    book_url: str | None = None
    page_count: int | None = None
    cover_url: str | None = None

    def fill(self, other: 'BookMetadata') -> 'BookMetadata':
        return BookMetadata(
            self.book_url or other.book_url,
            self.page_count or other.page_count,
            self.cover_url or other.cover_url,
        )


@dataclass(frozen=True)
class CacheEntry:
    metadata: BookMetadata
    expires_at: float


def normalize_isbn(value: str) -> str | None:
    """Validate the checksum and canonicalize ISBN-10 to ISBN-13."""
    isbn = re.sub(r'[\s-]', '', value).upper()
    if re.fullmatch(r'[0-9]{9}[0-9X]', isbn):
        digits = [int(c) for c in isbn[:9]] + [10 if isbn[-1] == 'X' else int(isbn[-1])]
        if sum((10 - i) * digit for i, digit in enumerate(digits)) % 11:
            return None
        base = '978' + isbn[:9]
        check = -sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(base)) % 10
        return base + str(check)
    if (
        re.fullmatch(r'97[89][0-9]{10}', isbn)
        and sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(isbn)) % 10 == 0
    ):
        return isbn
    return None


def _isbn10(isbn: str) -> str | None:
    if not isbn.startswith('978'):
        return None
    base = isbn[3:12]
    check = -sum((10 - i) * int(c) for i, c in enumerate(base)) % 11
    return base + ('X' if check == 10 else str(check))


def normalize_asin(value: str) -> str | None:
    asin = value.strip().upper()
    return asin if re.fullmatch(r'[A-Z0-9]{10}', asin) else None


def _positive_int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def _public_url(value: object, hosts: tuple[str, ...]) -> str | None:
    if not isinstance(value, str) or any(c.isspace() or ord(c) < 32 for c in value):
        return None
    try:
        url = urlsplit(value)
        if url.scheme in ('http', 'https') and url.netloc in hosts and url.path.startswith('/'):
            return f'https://{url.netloc}{url.path}'
    except ValueError:
        pass
    return None


def parse_metadata(value: object) -> BookMetadata:
    if not isinstance(value, dict):
        return BookMetadata()
    book_url = _public_url(value.get('url'), ('openlibrary.org',))
    if book_url and not re.fullmatch(
        r'https://openlibrary.org/books/OL\d+M(?:/[^/?#]+)?', book_url
    ):
        book_url = None
    cover = value.get('cover')
    cover_url = None
    if isinstance(cover, dict):
        for size in ('large', 'medium', 'small'):
            candidate = _public_url(cover.get(size), ('covers.openlibrary.org',))
            if candidate and re.fullmatch(
                r'https://covers.openlibrary.org/b/[^?#]+\.jpg', candidate
            ):
                cover_url = candidate + '?default=false'
                break
    return BookMetadata(book_url, _positive_int(value.get('number_of_pages')), cover_url)


def _match_text(value: str) -> str:
    # Normalize case, Unicode and punctuation, but retain words and volume numbers.
    return ' '.join(re.findall(r'\w+', unicodedata.normalize('NFKC', value).casefold()))


def parse_search(value: object, title: str, author: str) -> BookMetadata:
    """Only use an unambiguous exact work match; never infer edition page counts."""
    if not isinstance(value, dict) or not isinstance(docs := value.get('docs'), list):
        return BookMetadata()
    total = _positive_int(value.get('numFound'))
    if total is not None and total > len(docs):
        return BookMetadata()  # A truncated result cannot establish uniqueness.
    matches: dict[str, BookMetadata] = {}
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        name, names, key = doc.get('title'), doc.get('author_name'), doc.get('key')
        if not isinstance(name, str) or _match_text(name) != _match_text(title):
            continue
        if not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names):
            continue
        if _match_text(', '.join(names)) != _match_text(author):
            continue
        if not isinstance(key, str) or not re.fullmatch(r'/works/OL\d+W', key):
            continue
        cover_id = _positive_int(doc.get('cover_i'))
        matches[key] = BookMetadata(
            book_url=f'https://openlibrary.org{key}',
            cover_url=(
                f'https://covers.openlibrary.org/b/id/{cover_id}-L.jpg?default=false'
                if cover_id
                else None
            ),
        )
    return next(iter(matches.values())) if len(matches) == 1 else BookMetadata()


def parse_audiobook(value: object, asin: str) -> BookMetadata:
    if not isinstance(value, dict) or value.get('asin') != asin:
        return BookMetadata()
    cover = _public_url(
        value.get('image'),
        ('m.media-amazon.com', 'images-na.ssl-images-amazon.com', 'images.amazon.com'),
    )
    return BookMetadata(book_url=f'https://www.audible.com/pd/{asin}', cover_url=cover)


class MetadataResolver:
    def __init__(self, session: aiohttp.ClientSession) -> None:
        self.session = session
        self._cache: OrderedDict[tuple[str, ...], CacheEntry] = OrderedDict()
        self._next_request: dict[str, float] = {}

    async def _fetch(self, url: str, params: dict[str, str] | None = None) -> object:
        # Respect the anonymous Open Library request limit and avoid bursts.
        host = urlsplit(url).netloc
        delay = self._next_request.get(host, 0) - monotonic()
        if delay > 0:
            await asyncio.sleep(delay)
        self._next_request[host] = monotonic() + 1
        async with self.session.get(
            url,
            params=params,
            headers={'Accept': 'application/json', 'User-Agent': 'BookBeacon'},
            timeout=aiohttp.ClientTimeout(total=3),
            allow_redirects=False,
        ) as response:
            if response.status == 404:
                return {}
            if response.status != 200:
                response.raise_for_status()
                return {}
            return await response.json()

    async def _lookup(
        self,
        key: tuple[str, ...],
        url: str,
        params: dict[str, str] | None,
        parser: Callable[[object], BookMetadata],
    ) -> BookMetadata:
        entry = self._cache.get(key)
        if entry is not None and entry.expires_at > monotonic():
            self._cache.move_to_end(key)
            return entry.metadata
        metadata = BookMetadata()
        ttl = ERROR_CACHE_TTL
        try:
            metadata = parser(await self._fetch(url, params))
            ttl = CACHE_TTL if metadata.book_url and metadata.cover_url else EMPTY_CACHE_TTL
        except (aiohttp.ClientError, TimeoutError, ValueError) as exc:
            logger.debug('Public metadata lookup failed (%s)', type(exc).__name__)
        self._cache[key] = CacheEntry(metadata, monotonic() + ttl)
        self._cache.move_to_end(key)
        while len(self._cache) > MAX_CACHE_SIZE:
            self._cache.popitem(last=False)
        return metadata

    async def lookup(self, isbn: str) -> BookMetadata:
        canonical = normalize_isbn(isbn)
        if canonical is None:
            return BookMetadata()
        keys = [f'ISBN:{canonical}']
        if alternate := _isbn10(canonical):
            keys.append(f'ISBN:{alternate}')

        def parse(value: object) -> BookMetadata:
            metadata = BookMetadata()
            if isinstance(value, dict):
                for key in keys:
                    metadata = metadata.fill(parse_metadata(value.get(key)))
            return metadata

        return await self._lookup(
            ('isbn', canonical),
            OPEN_LIBRARY_API,
            {'bibkeys': ','.join(keys), 'jscmd': 'data', 'format': 'json'},
            parse,
        )

    async def lookup_asin(self, asin: str) -> BookMetadata:
        normalized = normalize_asin(asin)
        if normalized is None:
            return BookMetadata()
        asin = normalized
        return await self._lookup(
            ('asin', asin),
            f'{AUDNEXUS_API}/{asin}',
            None,
            lambda value: parse_audiobook(value, asin),
        )

    async def search(self, title: str, author: str) -> BookMetadata:
        return await self._lookup(
            ('search', _match_text(title), _match_text(author)),
            OPEN_LIBRARY_SEARCH,
            {
                'title': title,
                'author': author,
                'fields': 'key,title,author_name,cover_i',
                'limit': '20',
            },
            lambda value: parse_search(value, title, author),
        )

    async def enrich_activity(
        self, activity: ReadingActivity, settings: Settings
    ) -> ReadingActivity:
        if (
            not settings.use_openlibrary
            or settings.show_generic_status
            or activity.media_type == MediaType.PODCAST
        ):
            return activity
        needs_url = settings.show_book_title and not activity.book_url
        needs_cover = settings.show_book_cover and not activity.cover_url
        needs_pages = (
            settings.show_reading_progress
            and not activity.listening
            and activity.progress_unit in (None, 'pages')
            and activity.percentage is not None
            and not activity.page_count
        )
        if not (needs_url or needs_cover or needs_pages):
            return activity
        metadata = await self.lookup(activity.isbn)
        if settings.use_metadata_fallback:
            if (needs_url and not metadata.book_url) or (needs_cover and not metadata.cover_url):
                asin = normalize_asin(activity.asin)
                if activity.media_type == MediaType.AUDIOBOOK and asin:
                    metadata = metadata.fill(await self.lookup_asin(asin))
            if (
                ((needs_url and not metadata.book_url) or (needs_cover and not metadata.cover_url))
                and settings.show_book_title
                and settings.show_author
                and _match_text(activity.title)
                and _match_text(activity.author)
                and activity.title != 'Unknown book'
            ):
                metadata = metadata.fill(await self.search(activity.title, activity.author))
        return replace(
            activity,
            book_url=metadata.book_url if needs_url else activity.book_url,
            page_count=metadata.page_count if needs_pages else activity.page_count,
            page_number=None if needs_pages and metadata.page_count else activity.page_number,
            cover_url=metadata.cover_url if needs_cover else activity.cover_url,
        )
