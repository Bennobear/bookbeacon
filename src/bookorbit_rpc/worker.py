import logging
import threading
from queue import Queue

from .main import start_discord_rpc
from .service import Status

logger = logging.getLogger('RPC')


class RPCWorker:
    def __init__(
        self, ini_path: str, log_path: str, logs: Queue[logging.LogRecord], statuses: Queue[Status]
    ) -> None:
        self._paths = (ini_path, log_path)
        self._logs = logs
        self._statuses = statuses
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        try:
            start_discord_rpc(
                *self._paths,
                log_queue=self._logs,
                stop_event=self._stop,
                on_status=self._statuses.put,
            )
        except Exception as exc:
            logger.exception('RPC worker stopped unexpectedly')
            self._logs.put(
                logging.LogRecord(
                    'GUI', logging.ERROR, '', 0, f'Service stopped ({type(exc).__name__})', (), None
                )
            )
            self._statuses.put(Status(message='Service stopped; see logs'))

    def stop(self) -> None:
        self._stop.set()
