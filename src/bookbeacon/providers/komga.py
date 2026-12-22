"""Komga user-scoped books and progression API."""

from typing import Any

from ..models import ReadingActivity
from .base import ProviderError
from .http import (
    HTTPProvider,
    mapping,
    newest_first,
    number,
    object_response,
    percentage,
    positive_int,
    recent,
    rows,
    segment,
    stale,
    text,
    timestamp,
)


class KomgaProvider(HTTPProvider):
    async def authenticate(self) -> None:
        self.headers['X-API-Key'] = self.settings.api_key
        object_response(await self.request('/api/v2/users/me'))

    async def _epub_progress(self, book_id: str) -> float | None:
        try:
            result = await self.request(
                f'/api/v1/books/{segment(book_id)}/progression',
                allow_empty=True,
                accept='application/vnd.readium.progression+json',
            )
        except ProviderError as exc:
            # Older versions may lack a Readium locator endpoint. A valid recent
            # progress timestamp still establishes activity, but not a percentage.
            if exc.status in (400, 404, 405):
                return None
            raise

        locations = mapping(mapping(mapping(result).get('locator')).get('locations'))
        return percentage(locations.get('totalProgression'), fraction=True)

    async def _books(self, size: int) -> list[dict[str, Any]]:
        result = object_response(
            await self.request(
                '/api/v1/books/list',
                method='POST',
                params={'page': 0, 'size': size, 'sort': 'readProgress.readDate,desc'},
                body={'condition': {'readStatus': {'operator': 'is', 'value': 'IN_PROGRESS'}}},
            )
        )
        return rows(result.get('content'))

    async def reading_activities(self) -> list[ReadingActivity]:
        async for book in newest_first(
            self._books,
            50,
            read_date=lambda book: timestamp(mapping(book.get('readProgress')).get('readDate')),
        ):
            progress = mapping(book.get('readProgress'))
            date = timestamp(progress.get('readDate'))
            book_id = text(book.get('id'))
            if stale(date, self.settings.inactivity_timeout):
                break
            if not book_id or date is None or not recent(date, self.settings.inactivity_timeout):
                continue
            if progress.get('completed') is True:
                continue
            metadata, media = mapping(book.get('metadata')), mapping(book.get('media'))
            title = text(metadata.get('title')) or text(book.get('name')) or 'Unknown book'
            author = ', '.join(
                text(item.get('name'))
                for item in rows(metadata.get('authors') or [])
                if text(item.get('role')).lower() in ('writer', 'author', '')
                and text(item.get('name'))
            )
            pages = positive_int(media.get('pagesCount'))
            page = number(progress.get('page'))
            if text(media.get('mediaType')).lower() == 'application/epub+zip':
                # Komga's EPUB chapters are not printed pages.
                pct = await self._epub_progress(book_id)
                pages = None
            else:
                pct = (
                    percentage(page / pages, fraction=True) if page is not None and pages else None
                )
            if pct == 100:
                continue
            return [
                ReadingActivity(
                    book_id,
                    title,
                    author,
                    pct,
                    date,
                    isbn=text(metadata.get('isbn')),
                    page_count=pages,
                    page_number=positive_int(progress.get('page')) if pages else None,
                )
            ]
        return []
