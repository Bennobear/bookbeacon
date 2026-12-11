from dataclasses import dataclass

import requests
from packaging.version import Version

from . import __version__

REPOSITORY = 'Bennobear/bookorbit-rpc'
PROJECT_URL = f'https://github.com/{REPOSITORY}'
RELEASES_URL = f'{PROJECT_URL}/releases'


@dataclass(frozen=True)
class Release:
    version: str


def latest_release() -> Release | None:
    response = requests.get(
        f'https://api.github.com/repos/{REPOSITORY}/releases/latest',
        headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'BookOrbit-RPC'},
        timeout=8,
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    tag = response.json()['tag_name']
    remote = Version(tag)
    if remote > Version(__version__) and not remote.is_prerelease:
        return Release(str(remote))
    return None
