"""Composition root for reading providers."""

from collections.abc import Callable

import aiohttp

from ..config import Settings
from .audiobookshelf import AudiobookshelfProvider
from .base import ReadingProvider
from .bookorbit import BookOrbitClient
from .calibre import CalibreProvider
from .grimmory import GrimmoryProvider
from .kavita import KavitaProvider
from .komga import KomgaProvider

FACTORIES: dict[str, Callable[[aiohttp.ClientSession, Settings], ReadingProvider]] = {
    'bookorbit': BookOrbitClient,
    'komga': KomgaProvider,
    'kavita': KavitaProvider,
    'grimmory': GrimmoryProvider,
    'audiobookshelf': AudiobookshelfProvider,
    'calibre': CalibreProvider,
}


def create_provider(session: aiohttp.ClientSession, settings: Settings) -> ReadingProvider:
    return FACTORIES[settings.provider](session, settings)
