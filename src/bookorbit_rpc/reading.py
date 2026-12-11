"""Pure reading activity selection and presence formatting."""
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from typing import Any

from .config import Settings


@dataclass(frozen=True)
class ReadingActivity:
    book_id: int
    title: str
    author: str
    percentage: float
    updated_at: datetime
    isbn: str = ''


def parse_activity(book: dict[str, Any], progress: dict[str, Any]) -> ReadingActivity | None:
    try:
        timestamp = datetime.fromisoformat(progress['updatedAt'])
        percent = float(progress['percentage'])
        if timestamp.tzinfo is None or not isfinite(percent) or not 0 <= percent < 100:
            return None
        authors = ', '.join(a for a in book.get('authors', []) if isinstance(a, str))
        return ReadingActivity(int(book['id']), book.get('title') or 'Unknown book', authors,
                               percent, timestamp, str(book.get('isbn13') or book.get('isbn10') or ''))
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


def select_recent(activities: list[ReadingActivity], now: datetime, timeout: int) -> ReadingActivity | None:
    recent = [item for item in activities if 0 <= (now - item.updated_at).total_seconds() < timeout]
    return max(recent, key=lambda item: item.updated_at, default=None)


def presence_payload(activity: ReadingActivity, settings: Settings) -> dict[str, Any]:
    payload: dict[str, Any] = {'details': 'Reading a book'}
    if settings.show_generic_status:
        return payload
    if settings.show_book_title:
        payload['details'] = activity.title[:128].ljust(2)
    state = []
    if settings.show_author and activity.author:
        state.append(activity.author)
    if settings.show_reading_progress:
        state.append(f'{activity.percentage:g}% completed')
    if state:
        payload['state'] = ' · '.join(state)[:128].ljust(2)
    return payload
