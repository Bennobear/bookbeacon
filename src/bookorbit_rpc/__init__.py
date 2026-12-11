from importlib.metadata import PackageNotFoundError, version
from typing import Any

try:
    __version__ = version('bookorbit-rpc')
except PackageNotFoundError:
    __version__ = '0.2.0'


def start_discord_rpc(*args: Any, **kwargs: Any) -> None:
    from .main import start_discord_rpc as run

    run(*args, **kwargs)


__all__ = ['start_discord_rpc']
