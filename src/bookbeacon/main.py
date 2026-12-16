import argparse
import asyncio
import logging
import threading
from collections.abc import Callable
from contextlib import suppress
from logging.handlers import QueueHandler, RotatingFileHandler
from pathlib import Path
from queue import Queue

from . import __version__
from .config import Settings, get_default_paths, load_config
from .instance import AlreadyRunningError, InstanceLock
from .service import Status, monitor


class RPCError(RuntimeError):
    pass


async def run_until_stopped(
    settings: Settings,
    stop_event: threading.Event | None,
    on_status: Callable[[Status], None] | None = None,
) -> None:
    task = asyncio.create_task(monitor(settings, on_status))
    try:
        while not task.done():
            if stop_event is not None and stop_event.is_set():
                return
            await asyncio.wait({task}, timeout=0.2)
        await task
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


def start_discord_rpc(
    ini_path: str,
    log_path: str | None = None,
    *,
    log_queue: Queue[logging.LogRecord] | None = None,
    stop_event: threading.Event | None = None,
    overrides: list[str] | None = None,
    on_status: Callable[[Status], None] | None = None,
) -> None:
    config = load_config(ini_path, overrides)
    settings = Settings.from_config(config)
    logger = logging.getLogger('RPC')
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    handlers: list[logging.Handler] = []
    try:
        stream = logging.StreamHandler()
        stream.setLevel(config['log_level'].upper())
        handlers.append(stream)
        if log_path:
            Path(log_path).parent.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                log_path,
                maxBytes=config.getint('log_max_bytes', fallback=5242880),
                backupCount=config.getint('log_max_files', fallback=3),
                encoding='utf-8',
            )
            handlers.append(file_handler)
            file_handler.setLevel(config['log_level_file'].upper())
        if log_queue is not None:
            queue_handler = QueueHandler(log_queue)
            handlers.append(queue_handler)
            queue_handler.setLevel(config['log_level'].upper())
        for handler in handlers:
            handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
            logger.addHandler(handler)
        asyncio.run(run_until_stopped(settings, stop_event, on_status))
    finally:
        for handler in handlers:
            logger.removeHandler(handler)
            handler.close()


def main() -> None:
    ini, log = get_default_paths()
    parser = argparse.ArgumentParser(
        description='BookBeacon — Discord Rich Presence for readers and listeners'
    )
    parser.add_argument('-i', '--ini-path', default=ini)
    parser.add_argument('-l', '--log-path', default=log)
    parser.add_argument('-o', '--override', action='append')
    parser.add_argument('--version', action='version', version=__version__)
    args = parser.parse_args()
    try:
        with InstanceLock():
            start_discord_rpc(args.ini_path, args.log_path, overrides=args.override)
    except (AlreadyRunningError, ValueError, OSError) as exc:
        parser.error(str(exc))
    except KeyboardInterrupt:
        pass
