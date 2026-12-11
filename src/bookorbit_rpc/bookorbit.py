"""Read-only BookOrbit REST adapter. All wire-format knowledge lives here."""
from typing import Any

import aiohttp

from .config import Settings
from .reading import ReadingActivity, parse_activity


class BookOrbitError(RuntimeError):
    pass


class BookOrbitClient:
    def __init__(self, session: aiohttp.ClientSession, settings: Settings) -> None:
        self._session = session
        self._base = settings.host + '/api/v1'
        self._headers = {'Authorization': f'Bearer {settings.api_key}', 'Accept': 'application/json'}

    async def _get(self, path: str) -> Any:
        try:
            async with self._session.get(self._base + path, headers=self._headers, allow_redirects=False) as response:
                if response.status != 200:
                    raise BookOrbitError(f'BookOrbit returned HTTP {response.status} ({path.split("?")[0]})')
                return await response.json()
        except (aiohttp.ClientError, TimeoutError, ValueError) as exc:
            raise BookOrbitError(f'BookOrbit request failed ({type(exc).__name__})') from None

    async def authenticate(self) -> None:
        result = await self._get('/auth/me')
        if not isinstance(result, dict):
            raise BookOrbitError('Unexpected authentication response')

    async def reading_activities(self) -> list[ReadingActivity]:
        shelf = await self._get('/dashboard/scrollers/continue-reading?limit=20')
        if not isinstance(shelf, dict) or not isinstance(shelf.get('books'), list):
            raise BookOrbitError('Unexpected continue-reading response')
        result = []
        for book in shelf['books']:
            if not isinstance(book, dict) or not isinstance(book.get('id'), int):
                continue
            progress = await self._get(f'/books/{book["id"]}/progress')
            if not isinstance(progress, list):
                raise BookOrbitError('Unexpected reading-progress response')
            for row in progress:
                if isinstance(row, dict) and (activity := parse_activity(book, row)):
                    result.append(activity)
        return result
