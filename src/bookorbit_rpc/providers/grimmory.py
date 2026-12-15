"""Grimmory mobile API, using user credentials and short-lived access token."""

from ..models import ReadingActivity
from .base import ProviderError
from .http import (
    HTTPProvider,
    authors,
    object_response,
    percentage,
    positive_int,
    recent,
    rows,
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

    async def reading_activities(self) -> list[ReadingActivity]:
        result = await self.request('/api/v1/app/books/continue-reading', params={'limit': 20})
        activities = []
        for book in rows(result):
            book_id = positive_int(book.get('id'))
            updated = timestamp(book.get('lastReadTime'))
            if (
                book_id is None
                or updated is None
                or not recent(updated, self.settings.inactivity_timeout)
            ):
                continue
            if text(book.get('primaryFileType')).upper() == 'AUDIOBOOK':
                continue
            if text(book.get('readStatus')).upper() in ('READ', 'FINISHED', 'COMPLETED'):
                continue
            pct = percentage(book.get('readProgress'))
            if pct == 100:
                continue
            activities.append(
                ReadingActivity(
                    book_id,
                    text(book.get('title')) or 'Unknown book',
                    authors(book.get('authors')),
                    pct,
                    updated,
                    isbn=text(book.get('isbn13')) or text(book.get('isbn10')),
                    page_count=positive_int(book.get('pageCount')),
                )
            )
        return activities
