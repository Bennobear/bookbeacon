import asyncio
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import aiohttp

from .bookorbit import BookOrbitClient, BookOrbitError
from .config import Settings
from .discord import CONNECTION_ERRORS, DiscordClient
from .reading import ReadingActivity, presence_payload, select_recent

logger = logging.getLogger('RPC')
LOGO_ASSET = 'bookorbit_rpc'


@dataclass(frozen=True)
class Status:
    server: bool = False
    discord: bool = False
    activity: ReadingActivity | None = None
    message: str = 'Disconnected'


def reading_payload(activity: ReadingActivity, settings: Settings) -> dict[str, Any]:
    payload = presence_payload(activity, settings)
    if (
        not settings.show_generic_status
        and settings.show_book_cover
        and settings.use_openlibrary
        and re.fullmatch(r'(?:[0-9]{9}[0-9Xx]|[0-9]{13})', activity.isbn)
    ):
        payload['large_image'] = f'https://covers.openlibrary.org/b/isbn/{activity.isbn}-L.jpg'
    else:
        payload['large_image'] = LOGO_ASSET
        payload['large_text'] = 'BookOrbit'
    return payload


async def monitor(settings: Settings, on_status: Callable[[Status], None] | None = None) -> None:
    discord = DiscordClient(settings.client_id)
    previous: Status | None = None

    def report(status: Status) -> None:
        nonlocal previous
        if status != previous:
            if on_status is not None:
                on_status(status)
            if previous is None or status.message != previous.message:
                logger.info('%s', status.message)
            previous = status

    authenticated = False
    activity = None
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            bookorbit = BookOrbitClient(session, settings)
            while True:
                started = asyncio.get_running_loop().time()
                try:
                    if not authenticated:
                        await bookorbit.authenticate()
                        authenticated = True
                        logger.info('Connected to BookOrbit')
                    activities = await asyncio.wait_for(bookorbit.reading_activities(), 60)
                    activity = select_recent(
                        activities, datetime.now(UTC), settings.inactivity_timeout
                    )
                    if (
                        activity
                        and not settings.show_generic_status
                        and (settings.show_book_title or settings.show_reading_progress)
                    ):
                        activity = await bookorbit.enrich_activity(activity)
                    await discord.connect()
                    changed = await discord.publish(
                        reading_payload(activity, settings) if activity else None
                    )
                    if changed and activity:
                        logger.info('Reading presence updated')
                    report(
                        Status(
                            True,
                            True,
                            activity,
                            'Reading' if activity else 'Waiting for reading activity',
                        )
                    )
                except BookOrbitError as exc:
                    logger.warning('%s', exc)
                    authenticated = False
                    activity = None
                    await discord.close()
                    report(Status(message='Waiting for BookOrbit'))
                except CONNECTION_ERRORS as exc:
                    logger.debug('Connection interrupted (%s)', type(exc).__name__)
                    await discord.close()
                    report(Status(authenticated, False, activity, 'Waiting for Discord'))
                elapsed = asyncio.get_running_loop().time() - started
                await asyncio.sleep(max(0.1, settings.polling_rate - elapsed))
    finally:
        await discord.close()
        report(Status())
