"""Grimmory paginated books API, using user credentials and short-lived access token."""

from typing import Any

from ..models import ReadingActivity
from .base import ProviderError
from .http import (
    HTTPProvider,
    authors,
    mapping,
    newest_first,
    object_response,
    percentage,
    positive_int,
    recent,
    rows,
    stale,
    text,
    timestamp,
)


class GrimmoryProvider(HTTPProvider):
    async def authenticate(self) -> None:
        self.headers.pop('Authorization', None)
        result = object_response(
            await self.request(
                '/api/v1/auth/login',
                method='POST',
                body={'username': self.settings.username, 'password': self.settings.password},
            )
        )
        token = text(result.get('accessToken'))
        if not token:
            raise ProviderError('Missing access token in authentication response')
        self.headers['Authorization'] = f'Bearer {token}'

    async def _books(self, size: int) -> list[dict[str, Any]]:
        result = object_response(
            await self.request(
                '/api/v1/books/page',
                params={
                    'facet': [
                        'read_status:READING',
                        'read_status:RE_READING',
                        'read_status:PAUSED',
                        'file_type:PDF',
                        'file_type:EPUB',
                        'file_type:CBX',
                        'file_type:FB2',
                        'file_type:MOBI',
                        'file_type:AZW3',
                    ],
                    'sort': '-lastReadTime',
                    'size': size,
                },
            )
        )
        return rows(result.get('content'))

    async def reading_activities(self) -> list[ReadingActivity]:
        async for book in newest_first(
            self._books,
            48,
            read_date=lambda book: timestamp(book.get('lastReadTime')),
        ):
            book_id = positive_int(book.get('id'))
            updated = timestamp(book.get('lastReadTime'))
            if stale(updated, self.settings.inactivity_timeout):
                break
            if (
                book_id is None
                or updated is None
                or not recent(updated, self.settings.inactivity_timeout)
            ):
                continue
            primary_file = mapping(book.get('primaryFile'))
            if text(primary_file.get('bookType')).upper() == 'AUDIOBOOK':
                continue
            if text(book.get('readStatus')).upper() in ('READ', 'FINISHED', 'COMPLETED'):
                continue
            metadata = mapping(book.get('metadata'))
            pct = percentage(mapping(book.get('epubProgress')).get('percentage'))
            if pct == 100:
                continue
            return [
                ReadingActivity(
                    book_id,
                    text(metadata.get('title')) or 'Unknown book',
                    authors(metadata.get('authors')),
                    pct,
                    updated,
                    isbn=text(metadata.get('isbn13')) or text(metadata.get('isbn10')),
                    page_count=positive_int(metadata.get('pageCount')),
                )
            ]
        return []
