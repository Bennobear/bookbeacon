<!-- markdownlint-disable MD033 MD041 -->
<div align="center">
  <img alt="BookOrbit RPC" src="images/docs/bookorbit_rpc_banner.svg" width="600">
</div>

<p align="center"><strong>Discord Rich Presence for BookOrbit</strong></p>

<p align="center">
  <a href="https://github.com/Bennobear/bookorbit-rpc/releases"><img alt="GitHub release" src="https://img.shields.io/github/v/release/Bennobear/bookorbit-rpc"></a>
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-green"></a>
  <img alt="Discord Rich Presence" src="https://img.shields.io/badge/Discord-Rich%20Presence-5865F2">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white">
</p>

BookOrbit RPC is an unofficial desktop application that displays your current reading activity from BookOrbit in Discord Rich Presence. The application uses reading progress synchronized with your BookOrbit server, whether you read through the web reader, Apogee on iOS or another compatible reading client.

It runs locally alongside your Discord desktop client. No Discord user token, additional metadata API key, or publicly accessible BookOrbit server is required.

## Features

- Display book titles, authors, cover artwork and reading progress, including actual page numbers when available for compatible fixed-layout formats, or estimated page numbers.
- Clickable book titles linking to Hardcover when available.
- Automatic reading activity detection, reading session timer, inactivity timeout and connection retries.
- Configurable privacy settings, system tray integration and Windows startup.
- Automatic update checks.

## Screenshots

<div align="center">
  <img alt="BookOrbit RPC desktop interface" src="images/docs/bookorbit_rpc_gui.png" width="800">
  <p><strong>Desktop application</strong></p>
  <img alt="BookOrbit reading activity in Discord Rich Presence" src="images/docs/bookorbit_rpc_reading.png" width="400">
  <p><strong>Discord Rich Presence</strong></p>
</div>

## How It Works

```text
Apogee (iOS) ──┐
Kobo Reader* ──┼──> BookOrbit Server ──> BookOrbit RPC ──> Discord
Web Reader ────┘
```

*Dedicated e-reader synchronization frequency has not yet been verified.

BookOrbit RPC polls the server every five seconds by default and publishes recent reading activity. Presence is cleared after 300 seconds without a recent synchronized update. Both intervals are configurable.

> [!NOTE]
> Updates depend on when your reading device synchronizes with BookOrbit. BookOrbit RPC does not communicate directly with your reading device or detect individual page turns before they are synchronized. Synchronization frequency on dedicated e-readers such as Kobo has not yet been verified. If your device synchronizes less frequently than the inactivity timeout, presence may disappear while you are still reading. For compatible fixed-layout formats, actual page numbers are used when available; otherwise, page numbers are estimated from percentage and metadata page count and may differ from your reader's pagination.

## Requirements

- A running BookOrbit server and a valid BookOrbit API key.
- A computer that can reach the server, including local Docker or Unraid installations.
- A running Discord desktop client with [Activity Sharing](https://support.discord.com/hc/en-us/articles/7931156448919-Activity-Sharing-on-Discord-FAQ) enabled.
- [uv](https://docs.astral.sh/uv/getting-started/installation/) for running from source.

| Platform | Status |
| :--- | :--- |
| Windows | Tested |
| macOS | Tested |
| Linux | Tested |

## Installation

### Releases

Download the latest version from [GitHub Releases](https://github.com/Bennobear/bookorbit-rpc/releases/latest).

| Platform | Architectures | Package |
| :--- | :--- | :--- |
| Windows | x64, ARM64 | Installer (.exe) |
| macOS | Intel, Apple Silicon | Disk image (.dmg) |
| Linux | x64, x64 Legacy, ARM64 | AppImage |

Not every architecture-specific build has been tested.

### Homebrew (macOS)

Install BookOrbit RPC using [Homebrew](https://brew.sh/):

```bash
brew install --cask bennobear/tap/bookorbit-rpc
```

To upgrade:

```bash
brew update
brew upgrade --cask bookorbit-rpc
```

The [Homebrew tap](https://github.com/Bennobear/homebrew-tap) is automatically updated when a new stable release is published.

### Running from Source

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git, then run:

```bash
git clone https://github.com/Bennobear/bookorbit-rpc.git
cd bookorbit-rpc
uv sync --all-extras
uv run python -m bookorbit_rpc --gui
```

Alternatively, launch the GUI with `uv run bookorbit-rpc-gui`.

### Getting Started

1. Start Discord and BookOrbit RPC.
2. Enter your BookOrbit server URL, such as `http://192.168.1.100:3000` or `https://books.example.com`.
3. Enter your BookOrbit API key.
4. Choose which reading details to share. Enable Open Library cover lookup if desired.
5. Save your settings and connect.
6. Read a book and synchronize progress with BookOrbit.

Disconnect and reconnect after changing active connection settings.

## Configuration

Most settings can be changed through the desktop interface. The INI file uses a `[DEFAULT]` section.

| Key | Default | Description |
| :--- | :--- | :--- |
| `bookorbit_host` | — | BookOrbit server URL. |
| `bookorbit_api_key` | — | BookOrbit API key. |
| `polling_rate` | `5` | Seconds between reading activity checks. |
| `inactivity_timeout` | `300` | Maximum age of a reading update, in seconds. |
| `show_book_title` | `true` | Show the book title and available Hardcover link. |
| `show_author` | `true` | Show the author. |
| `show_reading_progress` | `true` | Show percentage and actual or estimated pages when available. |
| `show_book_cover` | `true` | Allow book cover artwork. |
| `show_generic_status` | `false` | Hide book details and display a generic activity. |
| `use_openlibrary` | `false` | Allow public ISBN-based cover lookup. |
| `start_minimized` | `false` | Minimize to tray after connecting successfully when launched automatically at Windows sign-in. |
| `close_to_tray` | `true` | Minimize to tray instead of quitting on window close. |
| `check_updates` | `true` | Check GitHub for newer stable releases at startup. |
| `log_level` | `INFO` | Console and GUI log level. |
| `log_level_file` | `DEBUG` | File log level. |
| `log_max_bytes` | `5242880` | Log rotation size in bytes. |
| `log_max_files` | `3` | Number of rotated log backups. |

The polling interval must be at least five seconds, and the inactivity timeout must be at least as long as the polling interval. Windows sign-in startup is managed through the current user's registry, not an INI setting.

### Book Covers and Links

BookOrbit RPC uses Hardcover IDs already present in BookOrbit metadata to generate book links. A Hardcover API token is not needed. If a valid ID is unavailable, the title is displayed without a link.

When enabled, Open Library provides public cover URLs using the book's ISBN. Artwork availability and quality depend on the source edition and Discord's rendering. The application uses its own logo when cover selection is disabled or no usable ISBN is available; missing images at the remote provider may still fail to render.

There is no need to expose your private BookOrbit server to the internet to display artwork.

### System Settings

- **Open BookOrbit RPC on Startup:** launch automatically at Windows sign-in.
- **Start Minimized (If Connected):** hide the window in the tray after both connections succeed when launched automatically at Windows sign-in. Manual launches open the window normally.
- **Close Button Minimizes to Tray:** keep the application running when closing its window; use the tray Quit action to exit.

The Help menu provides manual update checking alongside the automatic startup check.

## CLI Usage

```bash
uv run bookorbit-rpc --help
uv run bookorbit-rpc --version
uv run bookorbit-rpc -i bookorbit_rpc.ini -o polling_rate=5
```

| Option | Description |
| :--- | :--- |
| `-h`, `--help` | Show help and exit. |
| `-i`, `--ini-path` | Use a custom configuration file. |
| `-l`, `--log-path` | Use a custom log file. |
| `-o`, `--override` | Override a setting with `KEY=VALUE`; repeat as needed. |
| `--version` | Show the installed version. |

Set the server URL and API key in a private configuration file before launching CLI mode. The `BOOKORBIT_API_KEY` environment variable can override the configured key. CLI mode still requires a running compatible Discord desktop client.

Default configuration and log directories:

| Platform | Directory |
| :--- | :--- |
| Windows | `%AppData%\BookOrbit RPC` |
| macOS | `~/Library/Application Support/BookOrbit RPC` |
| Linux | `$XDG_CONFIG_HOME/bookorbit-rpc` or `~/.config/bookorbit-rpc` |

> [!NOTE]
> This development branch includes experimental multi-provider adapters. See [the provider documentation](docs/multi-provider.md) for setup, API details and validation status. The new providers have not yet been tested against live servers.

## Development

```bash
uv sync --all-extras
uv run ruff format --check src/ tests/
uv run ruff check src/
uv run mypy src/
uv run python -m unittest discover -s tests -v
```

On Windows, the included PowerShell script runs the quality checks and unit tests:

```powershell
.\check.ps1
.\check.ps1 -Fix -Run
```

The second command applies lint and formatting fixes, checks the code and launches the GUI if all checks pass.

GitHub Actions builds Windows installers using PyInstaller and Inno Setup, macOS disk images using PyInstaller and create-dmg, and Linux AppImages. A separate workflow automatically updates the Homebrew tap for stable releases.

## Troubleshooting

**Discord activity is not displayed:** Check that Discord is running, Activity Sharing is enabled, both connections succeed, and your BookOrbit API key is valid. Restart the RPC client after changing connection settings.

**Progress is not updating:** Confirm that the latest progress is visible in BookOrbit itself. The RPC client can only report synchronized activity, and clears old activity after the configured timeout.

**Cover is missing:** Enable both book covers and Open Library lookup, and check that the book has a valid ISBN. Some editions do not have public cover artwork.

**Title is not clickable:** Check that the book has a Hardcover metadata ID in BookOrbit.

When [reporting an issue](https://github.com/Bennobear/bookorbit-rpc/issues), include your operating system, BookOrbit and RPC versions, reading client, reproduction steps and relevant logs. Remove credentials and private server details before sharing.

## Privacy & Security

- BookOrbit RPC runs locally and does not require your Discord user token.
- Use a dedicated BookOrbit API key with the minimum permissions supported by your server.
- The API key is stored locally in the configuration file unless supplied through the environment. Keep that file private.
- Reading information published to Discord is subject to your Discord activity privacy settings.
- Open Library cover lookup uses public ISBN-based URLs. Discord and external artwork providers may receive book identifiers when artwork is enabled.
- Automatic update checks contact GitHub to retrieve release information.
- Enable generic activity to hide book details, or disable individual presence fields.

## Contributing

Bug reports, suggestions and contributions are welcome. Please read the [Contributing Guidelines](CONTRIBUTING.md) before submitting a pull request, and run the quality checks before submitting changes.

## Acknowledgements

BookOrbit RPC is derived from [Jellyfin RPC](https://github.com/kennethsible/jellyfin-rpc), originally developed by [Ken Sible](https://github.com/kennethsible) and its contributors. Its desktop integration and packaging workflow provided the foundation for this project.

Thanks also to the BookOrbit and Apogee developers, Open Library, Hardcover, PyPresence and the wider open-source community.

## License

BookOrbit RPC is licensed under the [MIT License](LICENSE). The original Jellyfin RPC copyright and license notices are retained in accordance with its MIT License.

## Disclaimer

BookOrbit RPC is an independent, unofficial community project. It is not affiliated with or endorsed by BookOrbit, Discord, Kobo, Apogee, Hardcover or Open Library. All trademarks belong to their respective owners.
