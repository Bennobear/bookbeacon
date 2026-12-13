import errno
import sys
from hashlib import sha256
from pathlib import Path
from typing import BinaryIO, Self

from .config import get_default_paths


class AlreadyRunningError(RuntimeError):
    pass


def lock_path() -> Path:
    return Path(get_default_paths()[0]).parent / 'instance.lock'


def activation_name() -> str:
    digest = sha256(str(lock_path().resolve()).encode()).hexdigest()[:24]
    return f'bookorbit-rpc-{digest}'


class InstanceLock:
    """OS-owned lock, automatically released even after a crash."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path if path is not None else lock_path()
        self._file: BinaryIO | None = None

    def __enter__(self) -> Self:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        stream = self.path.open('a+b')
        try:
            if sys.platform == 'win32':
                import msvcrt

                # Windows supports locking a byte beyond the end of a file.
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            stream.close()
            if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise AlreadyRunningError('BookOrbit RPC is already running.') from None
            raise
        self._file = stream
        return self

    def __exit__(self, *exc: object) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None
        # Never unlink the lock file: another process may already hold its inode.
