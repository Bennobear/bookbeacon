import asyncio
import logging
import re
from dataclasses import replace
from datetime import UTC, datetime
from math import isfinite
from time import monotonic
from typing import Any

import aiohttp

from ..config import Settings
from ..models import ReadingActivity
from .base import ProviderError

logger = logging.getLogger('RPC')


class BookOrbitError(ProviderError):
    pass


def hardcover_url(identifier: object) -> str | None:
    if not isinstance(identifier, (str, int)) or isinstance(identifier, bool):
        return None
    value = str(identifier).strip()
    if re.fullmatch(r'[0-9]+', value) and int(value) > 0:
        return f'https://hardcover.app/book/{value}'
    if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', value) and not value.isdigit():
        return f'https://hardcover.app/books/{value}'
    return None


def book_metadata(book: dict[str, Any]) -> tuple[str | None, int | None]:
    metadata = book.get('metadata')
    if not isinstance(metadata, dict):
        metadata = {}
    url = hardcover_url(book.get('hardcoverId')) or hardcover_url(metadata.get('hardcoverId'))
    pages = book.get('pageCount') or metadata.get('pageCount')
    return url, pages if type(pages) is int and pages > 0 else None


def parse_activity(book: dict[str, Any], progress: dict[str, Any]) -> ReadingActivity | None:
    try:
        timestamp = datetime.fromisoformat(progress['updatedAt'])
        percent = float(progress['percentage'])
        if timestamp.tzinfo is None or not isfinite(percent) or not 0 <= percent < 100:
            return None
        authors = ', '.join(a for a in book.get('authors', []) if isinstance(a, str))
        url, pages = book_metadata(book)
        # Only fixed-layout files have stable physical page positions. EPUB
        # positions may use a reader-specific pagination unrelated to metadata.
        files = book.get('files')
        page = progress.get('pageNumber')
        fixed_layout = isinstance(files, list) and any(
            isinstance(file, dict)
            and file.get('id') == progress.get('fileId')
            and progress.get('fileId') is not None
            and file.get('format') in ('pdf', 'cbz', 'cbr')
            for file in files
        )
        page_number = page if fixed_layout and type(page) is int and page > 0 else None
        return ReadingActivity(
            int(book['id']),
            book.get('title') or 'Unknown book',
            authors,
            percent,
            timestamp.astimezone(UTC),
            str(book.get('isbn13') or book.get('isbn10') or ''),
            url,
            pages,
            page_number,
        )
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


class BookOrbitClient:
    def __init__(self, session: aiohttp.ClientSession, settings: Settings) -> None:
        self._settings = settings
        self._session = session
        self._base = settings.host + '/api/v1'
        self._metadata_cache: dict[int | str, tuple[float, str | None, int | None]] = {}
        self._headers = {
            'Authorization': f'Bearer {settings.api_key}',
            'Accept': 'application/json',
        }

    async def _get(self, path: str) -> Any:
        try:
            async with self._session.get(
                self._base + path, headers=self._headers, allow_redirects=False
            ) as response:
                if response.status != 200:
                    raise BookOrbitError(
                        f'BookOrbit returned HTTP {response.status} ({path.split("?")[0]})'
                    )
                return await response.json()
        except (aiohttp.ClientError, TimeoutError, ValueError) as exc:
            raise BookOrbitError(f'BookOrbit request failed ({type(exc).__name__})') from None

    async def authenticate(self) -> None:
        result = await self._get('/auth/me')
        if not isinstance(result, dict):
            raise BookOrbitError('Unexpected authentication response')

    async def enrich_activity(self, activity: ReadingActivity) -> ReadingActivity:
        if self._settings.show_generic_status or not (
            (self._settings.show_book_title and not activity.book_url)
            or (self._settings.show_reading_progress and not activity.page_count)
        ):
            return activity
        now = monotonic()
        cached = self._metadata_cache.get(activity.book_id)
        if cached is None or now >= cached[0]:
            try:
                book = await self._get(f'/books/{activity.book_id}')
                url, pages = book_metadata(book) if isinstance(book, dict) else (None, None)
            except BookOrbitError as exc:
                logger.debug('Optional book metadata unavailable: %s', exc)
                url, pages = None, None
                # Retry transient detail failures sooner than absent metadata.
                self._metadata_cache[activity.book_id] = (now + 30, url, pages)
                return activity
            cached = (now + 300, url, pages)
            self._metadata_cache[activity.book_id] = cached
        return replace(
            activity,
            book_url=activity.book_url or cached[1],
            page_count=activity.page_count or cached[2],
        )

    async def reading_activities(self) -> list[ReadingActivity]:
        shelf = await self._get('/dashboard/scrollers/continue-reading?limit=20')
        if not isinstance(shelf, dict) or not isinstance(shelf.get('books'), list):
            raise BookOrbitError('Unexpected continue-reading response')
        semaphore = asyncio.Semaphore(4)

        async def read_book(book: dict[str, Any]) -> list[ReadingActivity]:
            async with semaphore:
                progress = await self._get(f'/books/{book["id"]}/progress')
            if not isinstance(progress, list):
                raise BookOrbitError('Unexpected reading-progress response')
            return [
                activity
                for row in progress
                if isinstance(row, dict) and (activity := parse_activity(book, row))
            ]

        tasks: list[asyncio.Task[list[ReadingActivity]]] = []
        for book in shelf['books']:
            if isinstance(book, dict) and isinstance(book.get('id'), int):
                tasks.append(asyncio.create_task(read_book(book)))
        try:
            batches = await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        return [activity for batch in batches for activity in batch]
