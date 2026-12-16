import os
import sys
from configparser import ConfigParser, SectionProxy
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from .provider_catalog import PROVIDERS

CLIENT_ID = '1580947006157881416'

DEFAULTS = {
    'provider': 'bookorbit',
    **{f'{key}_host': '' for key in PROVIDERS},
    **{f'{key}_api_key': '' for key, spec in PROVIDERS.items() if not spec.password_auth},
    **{f'{key}_username': '' for key, spec in PROVIDERS.items() if spec.password_auth},
    **{f'{key}_password': '' for key, spec in PROVIDERS.items() if spec.password_auth},
    'discord_client_id': CLIENT_ID,
    'polling_rate': '5',
    'inactivity_timeout': '300',
    'show_book_title': 'true',
    'show_author': 'true',
    'show_reading_progress': 'true',
    'show_generic_status': 'false',
    'show_book_cover': 'true',
    'use_openlibrary': 'false',
    'use_metadata_fallback': 'false',
    'log_level': 'INFO',
    'log_level_file': 'DEBUG',
    'log_max_bytes': '5242880',
    'log_max_files': '3',
    'start_minimized': 'false',
    'check_updates': 'true',
    'close_to_tray': 'true',
}


def _config_root(*, legacy: bool = False) -> Path:
    if sys.platform == 'win32':
        base = Path(os.getenv('APPDATA') or Path.home() / 'AppData/Roaming')
        root = base / ('BookOrbit RPC' if legacy else 'BookBeacon')
    elif sys.platform == 'darwin':
        base = Path.home() / 'Library/Application Support'
        root = base / ('BookOrbit RPC' if legacy else 'BookBeacon')
    else:
        base = Path(os.getenv('XDG_CONFIG_HOME') or Path.home() / '.config')
        root = base / ('bookorbit-rpc' if legacy else 'bookbeacon')
    return root


def get_default_paths() -> tuple[str, str]:
    root = _config_root()
    return str(root / 'bookbeacon.ini'), str(root / 'bookbeacon.log')


def load_config(path: str, overrides: list[str] | None = None) -> SectionProxy:
    parser = ConfigParser(defaults=DEFAULTS, interpolation=None)
    target = Path(path)
    if target.name == 'bookbeacon.ini' and not target.exists():
        try:
            default_path = Path(get_default_paths()[0])
        except RuntimeError:
            # Explicit paths must work even when no home directory is available.
            default_path = None
        if target == default_path:
            target = _config_root(legacy=True) / 'bookorbit_rpc.ini'
    parser.read(target, encoding='utf-8')
    config = parser['DEFAULT']
    config.pop('show_bookorbit_logo', None)
    for override in overrides or []:
        key, sep, value = override.partition('=')
        if not sep or key.strip().lower() not in DEFAULTS:
            raise ValueError('Invalid or unknown configuration override')
        config[key.strip()] = value.strip()
    return config


def save_config(path: str, config: SectionProxy) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    parser = ConfigParser(interpolation=None)
    parser['DEFAULT'] = dict(config)
    temp = target.with_suffix('.tmp')
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        parser.write(stream)
    temp.replace(target)


@dataclass(frozen=True)
class Settings:
    host: str
    api_key: str = field(repr=False)
    client_id: str
    polling_rate: int = 5
    inactivity_timeout: int = 300
    show_book_title: bool = True
    show_author: bool = True
    show_reading_progress: bool = True
    show_generic_status: bool = False
    show_book_cover: bool = True
    use_openlibrary: bool = False

    provider: str = 'bookorbit'
    username: str = field(default='', repr=False)
    password: str = field(default='', repr=False)
    use_metadata_fallback: bool = False

    @classmethod
    def from_config(cls, config: SectionProxy) -> 'Settings':
        provider = config.get('provider', 'bookorbit').strip().lower()
        if provider not in PROVIDERS:
            raise ValueError('Unknown reading provider')
        definition = PROVIDERS[provider]
        host = config[f'{provider}_host'].strip().rstrip('/')
        parsed = urlsplit(host)
        if (
            parsed.scheme not in ('http', 'https')
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or any(char.isspace() or ord(char) < 32 for char in host)
        ):
            raise ValueError('Enter a valid HTTP(S) server URL without credentials')
        # Accessing port also validates it.
        _ = parsed.port
        key = username = password = ''
        if definition.password_auth:
            username = config[f'{provider}_username'].strip()
            password = os.getenv(f'{provider.upper()}_PASSWORD') or config[f'{provider}_password']
            if not username or not password:
                raise ValueError(f'{definition.name} username and password are required')
        else:
            key = os.getenv(f'{provider.upper()}_API_KEY') or config[f'{provider}_api_key'].strip()
            if not key:
                raise ValueError(f'A {definition.name} API key is required')
        client_id = config['discord_client_id'].strip() or CLIENT_ID
        if not client_id.isascii() or not client_id.isdigit():
            raise ValueError('Enter your Discord application client ID')
        poll = config.getint('polling_rate', fallback=5)
        idle = config.getint('inactivity_timeout', fallback=300)
        if poll < 5 or idle < poll:
            raise ValueError('Polling must be at least 5 seconds and inactivity at least one poll')
        return cls(
            host,
            key,
            client_id,
            poll,
            idle,
            provider=provider,
            username=username,
            password=password,
            show_book_title=config.getboolean('show_book_title', fallback=True),
            show_author=config.getboolean('show_author', fallback=True),
            show_reading_progress=config.getboolean('show_reading_progress', fallback=True),
            show_generic_status=config.getboolean('show_generic_status', fallback=False),
            show_book_cover=config.getboolean('show_book_cover', fallback=True),
            use_openlibrary=config.getboolean('use_openlibrary', fallback=False),
            use_metadata_fallback=config.getboolean('use_metadata_fallback', fallback=False),
        )
