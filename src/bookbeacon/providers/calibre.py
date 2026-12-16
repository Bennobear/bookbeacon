"""Calibre Content Server's authenticated web-reader interface.

This is an internal API, not a stable third-party integration contract.
"""

from typing import Any
from urllib.parse import urlsplit

import aiohttp

from ..models import ReadingActivity
from .base import ProviderError
from .http import (
    HTTPProvider,
    authors,
    mapping,
    object_response,
    percentage,
    positive_int,
    recent,
    rows,
    segment,
    text,
    timestamp,
)


class CalibreProvider(HTTPProvider):
    _translations_hash: str = ''

    async def authenticate(self) -> None:
        # Calibre's auto authentication uses Digest on HTTP and Basic on HTTPS.
        if urlsplit(self.settings.host).scheme == 'https':
            self.auth = aiohttp.BasicAuth(self.settings.username, self.settings.password)
        else:
            self.middlewares = (
                aiohttp.DigestAuthMiddleware(
                    login=self.settings.username, password=self.settings.password
                ),
            )
        await self._recently_read()

    async def _recently_read(self) -> list[dict[str, Any]]:
        path = '/interface-data/update'
        if self._translations_hash:
            path += '/' + segment(self._translations_hash)
        result = object_response(await self.request(path))
        self._translations_hash = (
            text(mapping(result.get('translations')).get('hash')) or self._translations_hash
        )
        if not text(result.get('username')):
            raise ProviderError('Calibre requires an authenticated Content Server user')
        return rows(result.get('recently_read_by_user'))

    async def reading_activities(self) -> list[ReadingActivity]:
        activities = []
        for item in await self._recently_read():
            updated = timestamp(item.get('epoch'), divisor=1_000_000_000)
            book_id = positive_int(item.get('book_id'))
            library = text(item.get('library_id'))
            pct = percentage(item.get('pos_frac'), fraction=True)
            if book_id is None or not library or updated is None or pct == 100:
                continue
            if not recent(updated, self.settings.inactivity_timeout):
                continue
            book = await self.cached_object(f'/ajax/book/{book_id}/{segment(library)}')
            activities.append(
                ReadingActivity(
                    f'{library}:{book_id}',
                    text(book.get('title')) or 'Unknown book',
                    authors(book.get('authors')),
                    pct,
                    updated,
                    isbn=text(mapping(book.get('identifiers')).get('isbn')),
                )
            )
        return activities
