import re
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from typing import Any

from pypresence.types import ActivityType, StatusDisplayType

from .config import Settings


@dataclass(frozen=True)
class ReadingActivity:
    book_id: int
    title: str
    author: str
    percentage: float
    updated_at: datetime
    isbn: str = ''
    book_url: str | None = None
    page_count: int | None = None
    page_number: int | None = None


def hardcover_url(identifier: object) -> str | None:
    if not isinstance(identifier, (str, int)) or isinstance(identifier, bool):
        return None
    value = str(identifier).strip()
    if re.fullmatch(r'[0-9]+', value) and int(value) > 0:
        return f'https://hardcover.app/book/{value}'
    if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', value) and not value.isdigit():
        return f'https://hardcover.app/books/{value}'
    return None


def book_metadata(book: dict[str, Any]) -> tuple[str | None, int | None]:
    metadata = book.get('metadata')
    if not isinstance(metadata, dict):
        metadata = {}
    url = hardcover_url(book.get('hardcoverId')) or hardcover_url(metadata.get('hardcoverId'))
    pages = book.get('pageCount') or metadata.get('pageCount')
    return url, pages if type(pages) is int and pages > 0 else None


def parse_activity(book: dict[str, Any], progress: dict[str, Any]) -> ReadingActivity | None:
    try:
        timestamp = datetime.fromisoformat(progress['updatedAt'])
        percent = float(progress['percentage'])
        if timestamp.tzinfo is None or not isfinite(percent) or not 0 <= percent < 100:
            return None
        authors = ', '.join(a for a in book.get('authors', []) if isinstance(a, str))
        url, pages = book_metadata(book)
        # Only fixed-layout files have stable physical page positions. EPUB
        # positions may use a reader-specific pagination unrelated to metadata.
        files = book.get('files')
        page = progress.get('pageNumber')
        fixed_layout = isinstance(files, list) and any(
            isinstance(file, dict)
            and file.get('id') == progress.get('fileId')
            and progress.get('fileId') is not None
            and file.get('format') in ('pdf', 'cbz', 'cbr')
            for file in files
        )
        page_number = page if fixed_layout and type(page) is int and page > 0 else None
        return ReadingActivity(
            int(book['id']),
            book.get('title') or 'Unknown book',
            authors,
            percent,
            timestamp,
            str(book.get('isbn13') or book.get('isbn10') or ''),
            url,
            pages,
            page_number,
        )
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


def select_recent(
    activities: list[ReadingActivity], now: datetime, timeout: int
) -> ReadingActivity | None:
    recent = [item for item in activities if 0 <= (now - item.updated_at).total_seconds() < timeout]
    return max(recent, key=lambda item: item.updated_at, default=None)


def presence_payload(activity: ReadingActivity, settings: Settings) -> dict[str, Any]:
    payload: dict[str, Any] = {'details': 'Reading a book'}

    payload['activity_type'] = ActivityType.WATCHING
    payload['status_display_type'] = StatusDisplayType.DETAILS

    if settings.show_generic_status:
        return payload

    if settings.show_book_title:
        payload['details'] = activity.title[:128].ljust(2)
        if activity.book_url:
            payload['details_url'] = activity.book_url

    state = []

    if settings.show_author and activity.author:
        state.append(activity.author)

    if settings.show_reading_progress:
        progress = f'{min(99, round(activity.percentage))}%'
        if activity.page_count:
            page = min(
                activity.page_count,
                max(1, round(activity.page_count * activity.percentage / 100)),
            )
            # A reported page must fit the edition and roughly agree with progress.
            if (
                activity.page_number is not None
                and 1 <= activity.page_number <= activity.page_count
                and abs(activity.page_number - activity.page_count * activity.percentage / 100)
                <= max(1, activity.page_count * 0.02)
            ):
                page = activity.page_number
            progress = f'{page}/{activity.page_count} pages ({progress})'
        state.append(progress)

    if state:
        if len(state) == 2:
            state[0] = state[0][: max(0, 125 - len(state[1]))]
        payload['state'] = ' • '.join(state)[:128].ljust(2)

    return payload
