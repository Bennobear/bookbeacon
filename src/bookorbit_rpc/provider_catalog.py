"""Configuration metadata, independent of Qt and networking."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderDefinition:
    name: str
    placeholder: str
    password_auth: bool = False


PROVIDERS = {
    'bookorbit': ProviderDefinition('BookOrbit', 'http://localhost:3000'),
    'komga': ProviderDefinition('Komga', 'http://localhost:25600'),
    'kavita': ProviderDefinition('Kavita', 'http://localhost:5000'),
    'grimmory': ProviderDefinition('Grimmory', 'http://localhost:6060', True),
    'audiobookshelf': ProviderDefinition('Audiobookshelf', 'http://localhost:13378'),
    'calibre': ProviderDefinition('Calibre Content Server', 'http://localhost:8080', True),
}
