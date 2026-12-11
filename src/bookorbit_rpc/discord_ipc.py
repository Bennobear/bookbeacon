"""Windows IPC discovery compatibility for PyPresence."""

import logging
import os
import re
import sys

import pypresence.baseclient as baseclient

logger = logging.getLogger('RPC')

PIPE_DIRECTORY = '\\\\.\\pipe\\'
PIPE_PATTERN = re.compile(r'^discord-ipc-(\d+)$')

_original_get_ipc_path = baseclient.get_ipc_path


def discover_windows_pipe(pipe: int | None = None) -> str | None:
    """Discover Discord named pipes without filesystem existence checks."""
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
    """Use native discovery with a Windows named-pipe fallback."""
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
    """Enable the Windows IPC discovery workaround."""
    if sys.platform == 'win32':
        baseclient.get_ipc_path = get_ipc_path