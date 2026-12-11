from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version('bookorbit-rpc')
except PackageNotFoundError:
    __version__ = '0.1.0'


def start_discord_rpc(*args, **kwargs):
    from .main import start_discord_rpc as run
    return run(*args, **kwargs)


__all__ = ['start_discord_rpc']
