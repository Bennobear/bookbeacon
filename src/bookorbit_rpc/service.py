import asyncio
import logging
import re
import ssl
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import aiohttp
import certifi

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


@dataclass
class ReadingSession:
    book_id: int | None = None
    started_at: int | None = None
    last_update: datetime | None = None

    def update(self, activity: ReadingActivity | None, now: datetime, timeout: int) -> int | None:
        if activity is None:
            self.book_id = None
            self.started_at = None
            self.last_update = None
            return None

        if (
            self.started_at is None
            or self.book_id != activity.book_id
            or (
                self.last_update is not None
                and (activity.updated_at - self.last_update).total_seconds() >= timeout
            )
        ):
            self.started_at = int(now.timestamp() * 1000)

        self.book_id = activity.book_id
        self.last_update = activity.updated_at
        return self.started_at


@dataclass
class RetryBackoff:
    interval: float
    failures: int = 0
    next_attempt: float = 0

    def ready(self, now: float) -> bool:
        return now >= self.next_attempt

    def failed(self, now: float) -> None:
        delay = max(self.interval, min(60, self.interval * 2 ** min(self.failures, 6)))
        self.failures += 1
        self.next_attempt = now + delay

    def reset(self) -> None:
        self.failures = 0
        self.next_attempt = 0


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
    reading_session = ReadingSession()

    def report(status: Status) -> None:
        nonlocal previous
        if status != previous:
            if on_status is not None:
                on_status(status)
            if previous is None or status.message != previous.message:
                logger.info('%s', status.message)
            previous = status

    authenticated = False
    server_retry = RetryBackoff(settings.polling_rate)
    discord_retry = RetryBackoff(settings.polling_rate)
    activity: ReadingActivity | None = None
    loop = asyncio.get_running_loop()

    ssl_context = ssl.create_default_context()
    ssl_context.load_verify_locations(cafile=certifi.where())

    try:
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=10),
            connector=aiohttp.TCPConnector(ssl=ssl_context),
        ) as session:
            bookorbit = BookOrbitClient(session, settings)
            while True:
                started = loop.time()
                if server_retry.ready(started):
                    try:
                        if not authenticated:
                            await bookorbit.authenticate()
                            authenticated = True
                            logger.info('Connected to BookOrbit')
                        activities = await asyncio.wait_for(bookorbit.reading_activities(), 60)
                        now = datetime.now(UTC)
                        activity = select_recent(activities, now, settings.inactivity_timeout)
                        reading_session.update(activity, now, settings.inactivity_timeout)
                        if activity:
                            activity = await bookorbit.enrich_activity(activity)
                        server_retry.reset()
                    except (BookOrbitError, TimeoutError) as exc:
                        logger.warning('BookOrbit unavailable: %s', str(exc) or type(exc).__name__)
                        authenticated = False
                        activity = None
                        server_retry.failed(loop.time())
                        # Keep the session timestamp, but never advertise stale activity.
                        await discord.close()
                if authenticated:
                    payload = reading_payload(activity, settings) if activity else None
                    if payload is not None and reading_session.started_at is not None:
                        payload['start'] = reading_session.started_at
                    if discord_retry.ready(loop.time()):
                        try:
                            await discord.connect()
                            changed = await discord.publish(payload)
                            discord_retry.reset()
                            if changed and activity:
                                logger.info('Reading presence updated')
                        except CONNECTION_ERRORS as exc:
                            logger.debug('Connection interrupted (%s)', type(exc).__name__)
                            await discord.close()
                            discord_retry.failed(loop.time())
                    report(
                        Status(
                            True,
                            discord.connected,
                            activity,
                            ('Reading' if activity else 'Waiting for reading activity')
                            if discord.connected
                            else 'Waiting for Discord',
                        )
                    )
                else:
                    now = datetime.now(UTC)
                    if (
                        reading_session.last_update is not None
                        and (now - reading_session.last_update).total_seconds()
                        >= settings.inactivity_timeout
                    ):
                        reading_session.update(None, now, settings.inactivity_timeout)
                    report(Status(message='Waiting for BookOrbit'))
                await asyncio.sleep(max(0.1, settings.polling_rate - (loop.time() - started)))
    finally:
        await discord.close()
        report(Status())
