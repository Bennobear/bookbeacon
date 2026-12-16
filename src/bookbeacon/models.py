"""Provider-independent activity values; no networking or Discord dependency."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class MediaType(StrEnum):
    BOOK = 'book'
    AUDIOBOOK = 'audiobook'
    PODCAST = 'podcast'


@dataclass(frozen=True)
class ReadingActivity:
    # IDs are opaque and unique within the selected provider/account.
    book_id: int | str
    title: str
    author: str
    percentage: float | None  # 0–100; None means the provider cannot report it.
    updated_at: datetime  # Timestamp of actual server-side progress, never polling time.
    isbn: str = ''
    book_url: str | None = None  # Public link only; never a private server URL.
    page_count: int | None = None
    page_number: int | None = None
    media_type: MediaType = MediaType.BOOK
    position_seconds: float | None = None
    duration_seconds: float | None = None
    progress_unit: str | None = None  # e.g. chapter; never mislabel as printed pages.

    asin: str = ''  # Audible identifier when supplied by the provider.
    cover_url: str | None = None  # Public artwork only.

    @property
    def listening(self) -> bool:
        return self.media_type in (MediaType.AUDIOBOOK, MediaType.PODCAST)
