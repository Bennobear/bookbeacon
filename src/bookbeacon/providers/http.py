"""Shared HTTP transport and parsing helpers for remote adapters."""

from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime
from math import isfinite
from time import monotonic
from typing import Any
from urllib.parse import quote

import aiohttp

from ..config import Settings
from ..models import ReadingActivity
from .api_debug import APITracer
from .base import ProviderError


def segment(value: int | str) -> str:
    # Prevent a remote ID from escaping the intended URL path.
    if str(value) in ('', '.', '..'):
        raise ProviderError('Invalid remote identifier')
    return quote(str(value), safe='')


def mapping(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def object_response(value: object) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ProviderError('Unexpected object response')
    return value


def rows(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise ProviderError('Unexpected list response')
    return value


def text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ''


def authors(value: object) -> str:
    return ', '.join(text(item) for item in value if text(item)) if isinstance(value, list) else ''


def number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        result = float(value)
    except (ValueError, OverflowError):
        return None
    return result if isfinite(result) and result >= 0 else None


def positive_int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def percentage(value: object, *, fraction: bool = False) -> float | None:
    result = number(value)
    if result is None:
        return None
    result *= 100 if fraction else 1
    return result if result <= 100 else None


def timestamp(
    value: object, *, divisor: int | None = None, assume_utc: bool = False
) -> datetime | None:
    """Explicit epoch units per API, never infer seconds/milliseconds from magnitude."""
    try:
        if divisor is not None:
            numeric = number(value)
            return datetime.fromtimestamp(numeric / divisor, UTC) if numeric is not None else None
        if isinstance(value, str):
            date = datetime.fromisoformat(value)
            if date.tzinfo is None:
                return date.replace(tzinfo=UTC) if assume_utc else None
            return date.astimezone(UTC)
    except (OverflowError, OSError, ValueError):
        pass
    return None


def recent(date: datetime | None, timeout: int) -> bool:
    return date is not None and 0 <= (datetime.now(UTC) - date).total_seconds() < timeout


async def newest_first(
    fetch: Callable[[int], Awaitable[list[dict[str, Any]]]],
    fallback_size: int,
    *,
    initial: list[dict[str, Any]] | None = None,
    read_date: Callable[[dict[str, Any]], datetime | None] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Ask for one row. Only widen when the consumer rejects the first result."""
    first = initial if initial is not None else await fetch(1)
    if not first:
        return
    seen: set[int | str] = set()
    for attempt in range(2):
        batch = first if attempt == 0 else await fetch(fallback_size)
        if read_date is not None:
            oldest = datetime.min.replace(tzinfo=UTC)
            batch = sorted(batch, key=lambda row: read_date(row) or oldest, reverse=True)
        for row in batch[:fallback_size]:
            key = row.get('id')
            if isinstance(key, (str, int)) and not isinstance(key, bool):
                if key in seen:
                    continue
                seen.add(key)
            yield row
        # Some server versions ignore page size and return a whole page.
        if len(first) != 1:
            return


def stale(date: datetime | None, timeout: int) -> bool:
    """A stale row ends a descending search. A future or missing date does not."""
    return date is not None and (datetime.now(UTC) - date).total_seconds() >= timeout


class HTTPProvider:
    def __init__(self, session: aiohttp.ClientSession, settings: Settings) -> None:
        self.tracer = APITracer()
        self.session = session
        self.settings = settings
        self.headers: dict[str, str] = {'Accept': 'application/json'}
        self.auth: aiohttp.BasicAuth | None = None
        self.middlewares: tuple[aiohttp.ClientMiddlewareType, ...] = ()
        self._metadata: dict[str, tuple[float, dict[str, Any]]] = {}

    async def request(
        self,
        path: str,
        *,
        method: str = 'GET',
        params: dict[str, str | int | list[str]] | None = None,
        body: dict[str, Any] | None = None,
        allow_empty: bool = False,
        accept: str | None = None,
    ) -> Any:
        headers = self.headers.copy()
        if accept is not None:
            headers['Accept'] = accept

        started = monotonic()

        try:
            async with self.session.request(
                method,
                self.settings.host + path,
                headers=headers,
                auth=self.auth,
                params=params,
                json=body,
                allow_redirects=False,
                middlewares=self.middlewares,
            ) as response:
                result = None

                if self.tracer.enabled or response.status == 200:
                    try:
                        result = await response.json(content_type=None)
                    except (ValueError, UnicodeError, aiohttp.ClientError):
                        if self.tracer.enabled:
                            self.tracer.trace(
                                provider=type(self).__name__,
                                method=method,
                                path=path,
                                status=response.status,
                                duration=monotonic() - started,
                                response='[Non-JSON response]',
                                params=params,
                                body=body,
                            )
                        if response.status == 200:
                            raise
                    else:
                        self.tracer.trace(
                            provider=type(self).__name__,
                            method=method,
                            path=path,
                            status=response.status,
                            duration=monotonic() - started,
                            response=result,
                            params=params,
                            body=body,
                        )

                if response.status == 204 and allow_empty:
                    return None

                if response.status != 200:
                    raise ProviderError(
                        f'{method} {path} returned HTTP {response.status}',
                        status=response.status,
                    )

                return result

        except (aiohttp.ClientError, TimeoutError, ValueError) as exc:
            self.tracer.trace(
                provider=type(self).__name__,
                method=method,
                path=path,
                status=0,
                duration=monotonic() - started,
                response={'error': type(exc).__name__},
                params=params,
                body=body,
            )
            raise ProviderError(f'{method} {path} failed ({type(exc).__name__})') from None

    async def cached_object(self, path: str) -> dict[str, Any]:
        now = monotonic()
        entry = self._metadata.get(path)
        if entry is not None and entry[0] > now:
            return entry[1]
        value = object_response(await self.request(path))
        # Bound cache size; metadata is not reading progress.
        if len(self._metadata) >= 128:
            self._metadata.pop(next(iter(self._metadata)))
        self._metadata[path] = (now + 300, value)
        return value

    async def enrich_activity(self, activity: ReadingActivity) -> ReadingActivity:
        return activity
