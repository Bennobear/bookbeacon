"""Audiobookshelf personal media progress (no administrator token needed)."""

from dataclasses import dataclass
from datetime import datetime

import aiohttp

from ..config import Settings
from ..models import MediaType, ReadingActivity
from .http import (
    HTTPProvider,
    mapping,
    number,
    object_response,
    percentage,
    recent,
    rows,
    segment,
    text,
    timestamp,
)


@dataclass(frozen=True)
class Observation:
    audio: float | None
    ebook: float | None
    updated_at: datetime
    mode: MediaType | None


class AudiobookshelfProvider(HTTPProvider):
    def __init__(self, session: aiohttp.ClientSession, settings: Settings) -> None:
        super().__init__(session, settings)
        self._observed: dict[str, Observation] = {}

    async def authenticate(self) -> None:
        self.headers['Authorization'] = f'Bearer {self.settings.api_key}'
        object_response(await self.request('/api/me'))

    def _mode(
        self, key: str, audio: float | None, ebook: float | None, date: datetime
    ) -> MediaType | None:
        # ABS shares a lastUpdate field between audio and ebook progress. If both
        # exist, only a change in one modality can distinguish them reliably.
        previous = self._observed.get(key)
        mode: MediaType | None = None
        if audio is not None and ebook is not None:
            if previous:
                if previous.updated_at == date:
                    mode = previous.mode
                elif (audio != previous.audio) != (ebook != previous.ebook):
                    mode = MediaType.AUDIOBOOK if audio != previous.audio else MediaType.BOOK
        elif ebook is not None:
            mode = MediaType.BOOK
        elif audio is not None:
            mode = MediaType.AUDIOBOOK
        if len(self._observed) >= 1024 and key not in self._observed:
            self._observed.pop(next(iter(self._observed)))
        self._observed[key] = Observation(audio, ebook, date, mode)
        return mode

    async def reading_activities(self) -> list[ReadingActivity]:
        user = object_response(await self.request('/api/me'))
        activities = []
        for item in rows(user.get('mediaProgress')):
            item_id = text(item.get('libraryItemId'))
            episode_id = text(item.get('episodeId'))
            updated = timestamp(item.get('lastUpdate'), divisor=1000)
            if not item_id or updated is None:
                continue
            key = f'{item_id}:{episode_id}'
            audio = percentage(item.get('progress'), fraction=True)
            ebook = percentage(item.get('ebookProgress'), fraction=True)
            position = number(item.get('currentTime'))
            duration = number(item.get('duration'))
            # Zero-filled defaults are not evidence of a separate reading mode.
            if audio == 0 and not (duration or position or episode_id):
                audio = None
            if ebook == 0 and not text(item.get('ebookLocation')):
                ebook = None
            mode = self._mode(key, audio, ebook, updated)
            if mode is None or not recent(updated, self.settings.inactivity_timeout):
                continue
            pct = ebook if mode == MediaType.BOOK else audio
            if pct == 100 or (item.get('isFinished') is True and mode != MediaType.BOOK):
                continue
            book = await self.cached_object(f'/api/items/{segment(item_id)}?expanded=1')
            media = mapping(book.get('media'))
            metadata = mapping(media.get('metadata'))
            title = text(metadata.get('title')) or 'Unknown book'
            if episode_id:
                episode = next(
                    (e for e in rows(media.get('episodes') or []) if e.get('id') == episode_id),
                    None,
                )
                if episode is None:
                    continue
                title = text(episode.get('title')) or title
                mode = MediaType.PODCAST
            activities.append(
                ReadingActivity(
                    f'{key}:{mode}',
                    title,
                    text(metadata.get('authorName')) or text(metadata.get('author')),
                    pct,
                    updated,
                    isbn=text(metadata.get('isbn')),
                    asin=text(metadata.get('asin')),
                    media_type=mode,
                    position_seconds=position if mode != MediaType.BOOK else None,
                    duration_seconds=duration if mode != MediaType.BOOK else None,
                )
            )
        return activities
