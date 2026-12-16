"""Kavita on-deck discovery and per-chapter reading timestamps."""

from typing import Any

from ..models import ReadingActivity
from .bookorbit import hardcover_url
from .http import HTTPProvider, number, percentage, positive_int, recent, rows, text, timestamp


class KavitaProvider(HTTPProvider):
    async def _on_deck(self) -> list[dict[str, Any]]:
        return rows(
            await self.request(
                '/api/Series/on-deck',
                method='POST',
                params={'pageNumber': 1, 'pageSize': 20, 'libraryId': 0},
                body={},
            )
        )

    async def authenticate(self) -> None:
        self.headers['x-api-key'] = self.settings.api_key
        await self._on_deck()

    async def reading_activities(self) -> list[ReadingActivity]:
        activities = []
        inspected = 0
        for series in await self._on_deck():
            series_id = positive_int(series.get('id'))
            date = timestamp(series.get('latestReadDate'))
            if not series_id or (
                date is not None and not recent(date, self.settings.inactivity_timeout)
            ):
                continue
            # Some servers emit local series dates without an offset. Fall back
            # to a bounded number of chapter lookups, using their explicit UTC field.
            if inspected >= 5:
                break
            inspected += 1
            volumes = rows(
                await self.request('/api/Series/volumes', params={'seriesId': series_id})
            )
            candidates = []
            for volume in volumes:
                for chapter in rows(volume.get('chapters') or []):
                    updated = timestamp(chapter.get('lastReadingProgressUtc'), assume_utc=True)
                    chapter_id = positive_int(chapter.get('id'))
                    if chapter_id is not None and updated is not None:
                        candidates.append((updated, chapter_id, chapter))
            if not candidates:
                continue
            updated, chapter_id, chapter = max(candidates, key=lambda item: item[0])
            if not recent(updated, self.settings.inactivity_timeout):
                continue
            pages = positive_int(chapter.get('pages'))
            page = number(chapter.get('pagesRead'))
            pct = percentage(page / pages, fraction=True) if page is not None and pages else None
            if page is not None and pages and page >= pages:
                continue
            title = text(chapter.get('titleName')) or text(series.get('name')) or 'Unknown book'
            author = ', '.join(
                text(writer.get('name'))
                for writer in rows(chapter.get('writers') or [])
                if text(writer.get('name'))
            )
            fixed = chapter.get('format', series.get('format')) in (0, 1, 4)
            activities.append(
                ReadingActivity(
                    f'{series_id}:{chapter_id}',
                    title,
                    author,
                    pct,
                    updated,
                    isbn=text(chapter.get('isbn')),
                    book_url=hardcover_url(chapter.get('hardcoverId')),
                    page_count=pages if fixed else None,
                    page_number=positive_int(chapter.get('pagesRead')) if fixed else None,
                )
            )
        return activities
