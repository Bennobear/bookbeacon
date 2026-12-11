"""Manage the local Discord Rich Presence connection."""

import asyncio
import logging
from .discord_ipc import install_ipc_compatibility
from contextlib import suppress
from typing import Any

from pypresence.exceptions import PyPresenceException
from pypresence.presence import AioPresence

logger = logging.getLogger('RPC')

CONNECTION_TIMEOUT = 10
CLEANUP_TIMEOUT = 2

CONNECTION_ERRORS = (
    PyPresenceException,
    OSError,
    RuntimeError,
    TimeoutError,
    AssertionError,
)


class DiscordClient:
    """Encapsulate Discord connection and presence lifecycle."""

    def __init__(self, client_id: str) -> None:
        self._client_id = client_id
        self._rpc: AioPresence | None = None
        self._last: dict[str, Any] | None = None

    @property
    def connected(self) -> bool:
        return self._rpc is not None

    async def connect(self) -> None:
        """Establish a Discord connection if necessary."""
        if self.connected:
            return

        install_ipc_compatibility()

        rpc = AioPresence(self._client_id)

        try:
            await asyncio.wait_for(
                rpc.connect(),
                timeout=CONNECTION_TIMEOUT,
            )
        except (Exception, asyncio.CancelledError):
            self._close_transport(rpc)
            raise

        self._rpc = rpc
        self._last = None

        logger.info('Connected to Discord')

    async def publish(
        self,
        payload: dict[str, Any] | None,
    ) -> None:
        """Publish or clear the current reading activity."""
        if payload is None and not self.connected:
            return

        await self.connect()

        rpc = self._rpc

        if rpc is None or payload == self._last:
            return

        try:
            operation = (
                rpc.clear()
                if payload is None
                else rpc.update(**payload)
            )

            await asyncio.wait_for(
                operation,
                timeout=CONNECTION_TIMEOUT,
            )

        except CONNECTION_ERRORS:
            await self.close()
            raise

        self._last = payload

    @staticmethod
    def _close_transport(rpc: AioPresence) -> None:
        """Safely close an initialized or partial connection."""
        with suppress(*CONNECTION_ERRORS):
            rpc.close()

    async def close(self) -> None:
        """Clear presence and release connection resources."""
        rpc = self._rpc

        self._rpc = None
        self._last = None

        if rpc is None:
            return

        try:
            with suppress(*CONNECTION_ERRORS):
                await asyncio.wait_for(
                    rpc.clear(),
                    timeout=CLEANUP_TIMEOUT,
                )
        finally:
            self._close_transport(rpc)

        logger.debug('Discord connection closed')