"""Orchestrate independent BookOrbit and Discord clients."""
import asyncio
import logging
import re
from datetime import datetime, timezone

import aiohttp
from pypresence.exceptions import PyPresenceException

from .bookorbit import BookOrbitClient, BookOrbitError
from .config import Settings
from .discord import DiscordClient
from .reading import presence_payload, select_recent

logger = logging.getLogger('RPC')


async def monitor(settings: Settings) -> None:
    discord = DiscordClient(settings.client_id)
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            bookorbit = BookOrbitClient(session, settings)
            authenticated = False
            while True:
                try:
                    if not authenticated:
                        await bookorbit.authenticate()
                        authenticated = True
                        logger.info('Connected to BookOrbit')
                    activities = await asyncio.wait_for(bookorbit.reading_activities(), 60)
                    activity = select_recent(activities, datetime.now(timezone.utc), settings.inactivity_timeout)
                    payload = presence_payload(activity, settings) if activity else None
                    if payload and not settings.show_generic_status:
                        if settings.show_book_cover and settings.use_openlibrary and activity and re.fullmatch(r'[0-9Xx]{10}|[0-9]{13}', activity.isbn):
                            payload['large_image'] = f'https://covers.openlibrary.org/b/isbn/{activity.isbn}-L.jpg'
                            if settings.show_bookorbit_logo:
                                payload['small_image'] = 'bookorbit_rpc'
                        elif settings.show_bookorbit_logo:
                            payload['large_image'] = 'bookorbit_rpc'
                    await discord.publish(payload)
                    logger.info('Reading presence updated' if payload else 'No recent reading activity')
                except BookOrbitError as exc:
                    logger.warning('%s', exc)
                    authenticated = False
                    await discord.close()
                except (PyPresenceException, OSError, RuntimeError, TimeoutError) as exc:
                    logger.warning('Connection interrupted (%s); retrying', type(exc).__name__)
                    await discord.close()
                await asyncio.sleep(settings.polling_rate)
    finally:
        await discord.close()
