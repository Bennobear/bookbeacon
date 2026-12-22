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
    _initial: list[dict[str, Any]] | None = None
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
        self._initial = None
        self._initial = await self._recently_read()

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
        initial, self._initial = self._initial, None
        candidates = []
        items = initial if initial is not None else await self._recently_read()
        for item in items:
            updated = timestamp(item.get('epoch'), divisor=1_000_000_000)
            book_id = positive_int(item.get('book_id'))
            library = text(item.get('library_id'))
            pct = percentage(item.get('pos_frac'), fraction=True)
            if book_id is None or not library or updated is None or pct == 100:
                continue
            if not recent(updated, self.settings.inactivity_timeout):
                continue
            candidates.append((updated, book_id, library, pct))
        if not candidates:
            return []
        updated, book_id, library, pct = max(candidates, key=lambda row: row[0])
        book = await self.cached_object(f'/ajax/book/{book_id}/{segment(library)}')
        return [
            ReadingActivity(
                f'{library}:{book_id}',
                text(book.get('title')) or 'Unknown book',
                authors(book.get('authors')),
                pct,
                updated,
                isbn=text(mapping(book.get('identifiers')).get('isbn')),
            )
        ]
