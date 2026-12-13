import asyncio
import logging
from contextlib import suppress
from typing import Any

from pypresence.exceptions import PyPresenceException
from pypresence.presence import AioPresence

from .discord_ipc import install_ipc_compatibility

logger = logging.getLogger('RPC')

CONNECTION_TIMEOUT = 10
CLEANUP_TIMEOUT = 2

CONNECTION_ERRORS = (
    PyPresenceException,
    OSError,
    RuntimeError,
    TimeoutError,
    AssertionError,
    KeyError,
)


class DiscordClient:
    def __init__(self, client_id: str) -> None:
        self._client_id = client_id
        self._rpc: AioPresence | None = None
        self._last: dict[str, Any] | None = None

    @property
    def connected(self) -> bool:
        return self._rpc is not None

    async def connect(self) -> None:
        if self._rpc is not None:
            writer = getattr(self._rpc, 'sock_writer', None)
            reader = getattr(self._rpc, 'sock_reader', None)
            if not (
                (writer is not None and writer.is_closing())
                or (reader is not None and reader.at_eof())
            ):
                return
            await self.close()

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
    ) -> bool:
        if payload is None and not self.connected:
            return False

        await self.connect()

        rpc = self._rpc

        if rpc is None or payload == self._last:
            return False

        try:
            operation = rpc.clear() if payload is None else rpc.update(**payload)

            await asyncio.wait_for(
                operation,
                timeout=CONNECTION_TIMEOUT,
            )

        except CONNECTION_ERRORS:
            await self.close()
            raise

        self._last = payload
        return True

    @staticmethod
    def _close_transport(rpc: AioPresence) -> None:
        writer = getattr(rpc, 'sock_writer', None)
        if writer is not None:
            with suppress(*CONNECTION_ERRORS):
                writer.close()

    async def close(self) -> None:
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
