"""Contract used by the polling service, independently of server implementation."""

from typing import Protocol

from ..models import ReadingActivity


class ProviderError(RuntimeError):
    """Safe-to-log provider failure (never includes credentials or response body)."""

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class ReadingProvider(Protocol):
    async def authenticate(self) -> None: ...

    async def reading_activities(self) -> list[ReadingActivity]: ...

    async def enrich_activity(self, activity: ReadingActivity) -> ReadingActivity: ...
