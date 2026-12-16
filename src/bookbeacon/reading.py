from datetime import datetime
from typing import Any

from pypresence.types import ActivityType, StatusDisplayType

from .config import Settings
from .models import ReadingActivity
from .providers.bookorbit import parse_activity

__all__ = [
    'ReadingActivity',
    'format_duration',
    'format_progress',
    'parse_activity',
    'presence_payload',
    'select_recent',
]


def select_recent(
    activities: list[ReadingActivity], now: datetime, timeout: int
) -> ReadingActivity | None:
    recent = [item for item in activities if 0 <= (now - item.updated_at).total_seconds() < timeout]
    return max(recent, key=lambda item: item.updated_at, default=None)


def format_progress(activity: ReadingActivity) -> str:
    if activity.percentage is None:
        return ''
    progress = f'{min(99, round(activity.percentage))}%'
    if activity.listening:
        if activity.position_seconds is not None and activity.duration_seconds is not None:
            return (
                f'{format_duration(activity.position_seconds)}/'
                f'{format_duration(activity.duration_seconds)} ({progress})'
            )
        return progress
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
        unit = activity.progress_unit or 'pages'
        progress = f'{page}/{activity.page_count} {unit} ({progress})'
    return progress


def format_duration(seconds: float) -> str:
    hours, remainder = divmod(int(seconds), 3600)
    minutes, secs = divmod(remainder, 60)
    return f'{hours}:{minutes:02d}:{secs:02d}' if hours else f'{minutes}:{secs:02d}'


def presence_payload(activity: ReadingActivity, settings: Settings) -> dict[str, Any]:
    payload: dict[str, Any] = {
        'details': 'Listening to audio' if activity.listening else 'Reading a book'
    }

    payload['activity_type'] = (
        ActivityType.LISTENING if activity.listening else ActivityType.WATCHING
    )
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
        progress = format_progress(activity)
        if progress:
            state.append(progress)

    if state:
        if len(state) == 2:
            state[0] = state[0][: max(0, 125 - len(state[1]))]
        payload['state'] = ' • '.join(state)[:128].ljust(2)

    return payload
