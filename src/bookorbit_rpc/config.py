import os
import sys
from configparser import ConfigParser, SectionProxy
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

CLIENT_ID = '1580947006157881416'

DEFAULTS = {
    'bookorbit_host': '',
    'bookorbit_api_key': '',
    'discord_client_id': CLIENT_ID,
    'polling_rate': '5',
    'inactivity_timeout': '300',
    'show_book_title': 'true',
    'show_author': 'true',
    'show_reading_progress': 'true',
    'show_generic_status': 'false',
    'show_book_cover': 'true',
    'use_openlibrary': 'false',
    'log_level': 'INFO',
    'log_level_file': 'DEBUG',
    'log_max_bytes': '5242880',
    'log_max_files': '3',
    'start_minimized': 'false',
    'check_updates': 'true',
    'close_to_tray': 'true',
}


def get_default_paths() -> tuple[str, str]:
    if sys.platform == 'win32':
        root = Path(os.getenv('APPDATA') or Path.home() / 'AppData/Roaming') / 'BookOrbit RPC'
    elif sys.platform == 'darwin':
        root = Path.home() / 'Library/Application Support/BookOrbit RPC'
    else:
        root = Path(os.getenv('XDG_CONFIG_HOME') or Path.home() / '.config') / 'bookorbit-rpc'
    return str(root / 'bookorbit_rpc.ini'), str(root / 'bookorbit_rpc.log')


def load_config(path: str, overrides: list[str] | None = None) -> SectionProxy:
    parser = ConfigParser(defaults=DEFAULTS, interpolation=None)
    parser.read(path, encoding='utf-8')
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

    @classmethod
    def from_config(cls, config: SectionProxy) -> 'Settings':
        host = config['bookorbit_host'].strip().rstrip('/')
        parsed = urlsplit(host)
        if (
            parsed.scheme not in ('http', 'https')
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError('Enter a valid HTTP(S) BookOrbit server URL without credentials')
        key = os.getenv('BOOKORBIT_API_KEY') or config['bookorbit_api_key'].strip()
        client_id = config['discord_client_id'].strip() or CLIENT_ID
        if not key:
            raise ValueError('A BookOrbit API key is required')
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
            **{
                name: config.getboolean(name, fallback=DEFAULTS[name] == 'true')
                for name in (
                    'show_book_title',
                    'show_author',
                    'show_reading_progress',
                    'show_generic_status',
                    'show_book_cover',
                    'use_openlibrary',
                )
            },
        )
