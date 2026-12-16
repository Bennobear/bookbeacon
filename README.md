# BookBeacon

<p align="center">
  <img alt="BookBeacon — Broadcast your story" src="images/docs/bookbeacon_banner.svg" width="800">
</p>

<p align="center"><strong>Universal Discord Rich Presence for readers and listeners.</strong></p>

<p align="center">
  <a href="https://github.com/Bennobear/bookbeacon/releases"><img alt="GitHub release" src="https://img.shields.io/github/v/release/Bennobear/bookbeacon"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-blue"></a>
</p>

BookBeacon (formerly BookOrbit RPC) is an independent desktop application that shares your current reading or listening activity on Discord. Connect your self-hosted library, read or listen with a compatible client, and let BookBeacon publish your progress automatically.

It runs locally alongside Discord. No Discord user token, extra metadata API key or publicly accessible reading server is required.

> [!NOTE]
> The multi-provider rebrand is currently a development build. All six providers below have passed initial live-server smoke tests; full cross-platform, device and edge-case validation is still pending. Existing public releases may still be named BookOrbit RPC until the first BookBeacon release is published.

## Features

- Rich Presence for ebooks, comics, manga and audiobooks, with podcast support implemented in the Audiobookshelf adapter.
- Book title, author, progress, elapsed activity time and optional public artwork and book links.
- Actual or estimated page numbers when suitable page-count metadata is available; playback position and duration for audio.
- Configurable privacy controls, polling interval and inactivity timeout.
- Automatic reconnection, rotating logs, system tray integration and Windows sign-in startup.
- Desktop GUI and command-line mode; support for Windows, macOS and Linux.

## Screenshots

<div align="center">
  <img alt="BookBeacon RPC desktop interface" src="images/docs/bookbeacon_rpc_gui.png" width="800">
  <p><strong>Desktop application</strong></p>
  <img alt="BookBeacon reading activity in Discord Rich Presence" src="images/docs/bookbeacon_rpc_reading.png" width="400">
  <p><strong>Discord Rich Presence</strong></p>
</div>

## Supported servers

| Provider | Authentication | Initial validation |
| --- | --- | --- |
| BookOrbit | User API key | Reading smoke test passed |
| [Komga](https://komga.org/) | User API key | Reading smoke test passed |
| [Kavita](https://www.kavitareader.com/) | User Auth Key | Reading smoke test passed |
| [Grimmory](https://grimmory.org/) | Username and password | EPUB smoke test passed |
| [Audiobookshelf](https://www.audiobookshelf.org/) | Personal API key | Ebook and audiobook smoke tests passed; podcasts pending |
| [Calibre Content Server](https://manual.calibre-ebook.com/en/server.html) | Username and password | Web-reader smoke test passed |

Calibre-Web, Calibre-Web Automated and legacy BookLore are not supported yet. See [provider implementation notes](docs/multi-provider.md) for API details and limitations.

## How it works

```text
Reading / listening client
          |
          v
   Your reading server
          |
          v
      BookBeacon  ---->  Discord desktop client
```

BookBeacon polls one selected server every five seconds by default and publishes the most recent eligible reading or listening activity. Presence clears after 300 seconds without a recent synchronized update. Both intervals are configurable.

BookBeacon reports synchronized activity, not direct device activity. Dedicated readers and external clients may synchronize infrequently. Page estimates can differ from reader pagination, and audio pause detection is timeout-based. Native Kobo and KOReader behavior remains to be verified for each provider.

## Installation

### Releases

After the first BookBeacon release, download the appropriate package from [GitHub Releases](https://github.com/Bennobear/bookbeacon/releases).

| Platform | Architectures | Package |
| --- | --- | --- |
| Windows | x64, ARM64 | Installer (.exe) |
| macOS | Intel, Apple Silicon | Disk image (.dmg) |
| Linux | x64, x64 Legacy, ARM64 | AppImage |

Not every architecture-specific build has been tested. The desktop Discord client must be running with Activity Sharing enabled.

### Homebrew (macOS)

Once the new cask has been published:

```bash
brew install --cask bennobear/tap/bookbeacon
```

To upgrade BookBeacon:

```bash
brew update
brew upgrade --cask bookbeacon
```

### Running from source

Install Git and [uv](https://docs.astral.sh/uv/getting-started/installation/). Clone the repository (select the multi-provider development branch while it is unmerged):

```bash
git clone https://github.com/Bennobear/bookbeacon.git
cd bookbeacon
uv sync --locked --all-extras
uv run bookbeacon-gui
```

Alternatively, launch with `uv run python -m bookbeacon --gui`.

### Getting started

1. Start Discord and BookBeacon.
2. Select your reading server in the provider dropdown.
3. Enter its root URL (for example, `http://localhost:25600` for Komga), without appending `/api`.
4. Enter the appropriate API key or username and password.
5. Choose which details to share and whether to enable Open Library lookup.
6. Save and connect. Read or listen using a client that synchronizes progress to your server.

Disconnect and reconnect before switching providers or changing connection settings. Credentials for different providers are retained separately.

## Configuration

Most settings can be changed through the GUI. The INI uses a `[DEFAULT]` section.

| Key | Default | Description |
| --- | --- | --- |
| `provider` | `bookorbit` | Selected provider ID. |
| `<provider>_host` | Empty | Server root URL. |
| `<provider>_api_key` | Empty | API key for key-based providers. |
| `<provider>_username` | Empty | Username for password-based providers. |
| `<provider>_password` | Empty | Password for password-based providers. |
| `discord_client_id` | Built-in ID | Discord application ID. |
| `polling_rate` | `5` | Seconds between polls (minimum 5). |
| `inactivity_timeout` | `300` | Maximum age of recent progress (at least one poll). |
| `show_book_title` | `true` | Share title and available link. |
| `show_author` | `true` | Share author. |
| `show_reading_progress` | `true` | Share percentage, pages or audio times. |
| `show_book_cover` | `true` | Allow cover artwork. |
| `show_generic_status` | `false` | Hide book-specific details. |
| `use_openlibrary` | `false` | Allow public ISBN-based metadata enrichment. |
| `start_minimized` | `false` | Minimize after successful Windows startup connection. |
| `close_to_tray` | `true` | Minimize instead of quitting on window close. |
| `check_updates` | `true` | Check GitHub for newer stable releases. |
| `log_level` | `INFO` | Console and GUI log level. |
| `log_level_file` | `DEBUG` | File log level. |
| `log_max_bytes` | `5242880` | Log rotation size. |
| `log_max_files` | `3` | Number of log backups. |

Provider IDs: `bookorbit`, `komga`, `kavita`, `grimmory`, `audiobookshelf`, `calibre`.

### Covers, links and page counts

When Open Library lookup is enabled, BookBeacon uses ISBNs to retrieve public artwork, available book links and missing page-count metadata. Provider-supplied metadata takes precedence where available, including Hardcover links from BookOrbit. A missing ISBN or unavailable edition may leave artwork, links or page counts unavailable. Audiobooks without ISBNs may fall back to the application logo; ASIN-based and title/author fallback lookup are not implemented yet.

### Configuration locations

| Platform | Directory |
| --- | --- |
| Windows | `%AppData%\BookBeacon` |
| macOS | `~/Library/Application Support/BookBeacon` |
| Linux | `$XDG_CONFIG_HOME/bookbeacon` or `~/.config/bookbeacon` |

The default files are `bookbeacon.ini` and `bookbeacon.log`. If the new default INI is absent, BookBeacon reads the previous BookOrbit RPC default INI. Saving settings creates the new INI without deleting the old file. See [migration notes](docs/rebrand.md) for startup and package migration.

## CLI usage

```bash
uv run bookbeacon --help
uv run bookbeacon --version
uv run bookbeacon -i bookbeacon.ini -o polling_rate=5
```

| Option | Description |
| --- | --- |
| `-h`, `--help` | Show help and exit. |
| `-i`, `--ini-path` | Use a custom INI file. |
| `-l`, `--log-path` | Use a custom log file. |
| `-o`, `--override` | Override a setting with `KEY=VALUE`; repeat as needed. |
| `--version` | Show the installed version. |

Use a private configuration file and supply secrets through the matching provider environment variable where possible: `BOOKORBIT_API_KEY`, `KOMGA_API_KEY`, `KAVITA_API_KEY`, `AUDIOBOOKSHELF_API_KEY`, `GRIMMORY_PASSWORD` or `CALIBRE_PASSWORD`.

## Development

```bash
uv sync --locked --all-extras
uv run ruff format --check src/
uv run ruff check src/
uv run mypy src/
uv run python -m unittest discover -s tests -v
```

On Windows, run `./check.ps1` in PowerShell, or `./check.ps1 -Fix -Run` to apply formatting/lint fixes, run checks and launch the GUI if successful.

For provider debugging, set `BOOKBEACON_API_DEBUG=1` before launching. The application writes `api-debug.log` to the working directory. Debug logs can contain private book metadata and other sensitive information even after automated credential redaction. Review before sharing.

GitHub Actions builds Windows installers (PyInstaller and Inno Setup), macOS disk images and Linux AppImages. A separate workflow publishes the Homebrew cask for stable releases.

## Troubleshooting

- **No Discord activity:** Check Discord Activity Sharing, server authentication and connection status. Verify that the reader or player is synchronizing to the selected server.
- **Progress stops updating:** Check the server's own reading activity and adjust the inactivity timeout if the device syncs infrequently.
- **Missing artwork or links:** Enable Open Library lookup and check the edition's ISBN. Not every edition has public metadata. Reconnect after editing metadata to clear the session cache.
- **Calibre authentication fails:** Enable authenticated Content Server access and restart the server after creating a user. Use the authenticated browser reader, not the standalone viewer.

When [reporting an issue](https://github.com/Bennobear/bookbeacon/issues), include the selected provider, server and application versions, operating system, reading client and reproduction steps. Remove secrets and private server details from logs and screenshots.

## Privacy and security

BookBeacon runs locally. It does not need your Discord user token. Use least-privilege provider credentials and HTTPS where possible. Credentials in the INI are stored locally, not in an OS credential vault. Reading details are shared according to your Discord privacy settings. Optional Open Library lookup sends book identifiers to public metadata services; update checks contact GitHub. Generic status hides book-specific presence details.

## Contributing and acknowledgements

See [CONTRIBUTING.md](CONTRIBUTING.md) for development and contribution guidelines.

BookBeacon is derived from [Jellyfin RPC](https://github.com/kennethsible/jellyfin-rpc) by Ken Sible and contributors. Thanks to the supported server and reading-client developers, Open Library, Hardcover, PyPresence and the wider open-source community.

## License and disclaimer

Licensed under the [MIT License](LICENSE). Original copyright and license notices are preserved. BookBeacon is an independent, unofficial project and is not affiliated with or endorsed by Discord or any supported server or metadata service. All trademarks belong to their respective owners.
