"""Optional API response tracing for provider development."""

import json
import logging
import os
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

SENSITIVE_FIELDS = {
    'authorization',
    'apikey',
    'authkey',
    'opdskey',
    'password',
    'passwd',
    'secret',
    'clientsecret',
    'token',
    'accesstoken',
    'refreshtoken',
    'idtoken',
    'jwt',
    'cookie',
    'setcookie',
    'sessiontoken',
    'credential',
    'credentials',
}


def redact(value: Any) -> Any:
    """Recursively remove common credential fields from JSON data."""
    if isinstance(value, dict):
        return {
            key: (
                '[REDACTED]'
                if re.sub(r'[^a-z0-9]', '', str(key).lower()) in SENSITIVE_FIELDS
                else redact(item)
            )
            for key, item in value.items()
        }

    if isinstance(value, list):
        return [redact(item) for item in value]

    return value


class APITracer:
    def __init__(self) -> None:
        self.enabled = (
            os.getenv('BOOKBEACON_API_DEBUG', os.getenv('BOOKORBIT_RPC_API_DEBUG')) == '1'
        )
        self.logger = logging.getLogger('RPC.API')

        if not self.enabled or self.logger.handlers:
            return

        path = Path.cwd() / 'api-debug.log'

        handler = RotatingFileHandler(
            path,
            maxBytes=10 * 1024 * 1024,
            backupCount=2,
            encoding='utf-8',
        )

        handler.setFormatter(logging.Formatter('%(asctime)s %(message)s'))

        self.logger.addHandler(handler)
        self.logger.setLevel(logging.DEBUG)
        self.logger.propagate = False

    def trace(
        self,
        *,
        provider: str,
        method: str,
        path: str,
        status: int,
        duration: float,
        response: Any,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
    ) -> None:
        if not self.enabled:
            return

        record = {
            'provider': provider,
            'method': method,
            'endpoint': path,
            'status': status,
            'duration_ms': round(duration * 1000, 2),
            'parameters': params,
            'request_body': body,
            'response': response,
        }

        self.logger.debug(
            '\n%s\n%s',
            json.dumps(
                redact(record),
                indent=2,
                ensure_ascii=False,
                default=str,
            ),
            '=' * 80,
        )
