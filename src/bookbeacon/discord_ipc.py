import logging
import os
import re
import sys
from collections.abc import Callable
from typing import cast

from pypresence import baseclient

logger = logging.getLogger('RPC')

PIPE_DIRECTORY = '\\\\.\\pipe\\'
PIPE_PATTERN = re.compile(r'^discord-ipc-(\d+)$')

_original_get_ipc_path = cast(
    Callable[[int | None], str | None],
    getattr(baseclient, 'get_ipc_path'),  # noqa: B009
)


def discover_windows_pipe(pipe: int | None = None) -> str | None:
    try:
        entries = os.listdir(PIPE_DIRECTORY)
    except OSError:
        return None

    candidates: list[tuple[int, str]] = []

    for entry in entries:
        match = PIPE_PATTERN.fullmatch(entry)

        if match is None:
            continue

        pipe_number = int(match.group(1))

        if pipe is not None and pipe_number != pipe:
            continue

        candidates.append((pipe_number, entry))

    if not candidates:
        return None

    _, name = min(candidates)

    return f'{PIPE_DIRECTORY}{name}'


def get_ipc_path(pipe: int | None = None) -> str | None:
    path = _original_get_ipc_path(pipe)

    if path is not None:
        return path

    if sys.platform != 'win32':
        return None

    path = discover_windows_pipe(pipe)

    if path is not None:
        logger.debug('Using Windows IPC discovery fallback: %s', path)

    return path


def install_ipc_compatibility() -> None:
    if sys.platform == 'win32':
        setattr(baseclient, 'get_ipc_path', get_ipc_path)  # noqa: B010
