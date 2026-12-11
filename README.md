<!-- markdownlint-disable MD033 MD041 -->
<div align="center">
  <img alt="BookOrbit RPC Banner" src="images/docs/bookorbit_rpc_banner.svg" width="600">
</div>

<p align="center">
  <strong>Discord Rich Presence for BookOrbit</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License" />
  <img src="https://img.shields.io/badge/status-in%20development-orange" alt="Development Status" />
  <img src="https://img.shields.io/badge/Discord-Rich%20Presence-5865F2" alt="Discord Rich Presence" />
  <img src="https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white" alt="Python" />
</p>

BookOrbit RPC is an unofficial desktop application designed to display your current reading activity from BookOrbit in your Discord Rich Presence.

Whether you're reading on your Kobo, using Apogee on iOS, or reading directly through BookOrbit, BookOrbit RPC aims to keep your Discord activity updated using the reading progress synchronized with your BookOrbit server.

The application runs locally on your computer and communicates with your BookOrbit server and Discord desktop client.

> [!IMPORTANT]
> BookOrbit RPC is currently under development. Some features described in this README are planned and may not yet be available.

## Features

### Planned Functionality

- Display your currently reading book in Discord.
- Display book titles and authors.
- Display book cover artwork.
- Display reading progress as a percentage.
- Support reading progress synchronized through Apogee and Kobo.
- Automatically detect recent reading activity.
- Automatically clear Discord activity after a configurable period of inactivity.
- Support self-hosted BookOrbit instances, including Docker and Unraid installations.
- Support local and remote BookOrbit servers.
- Configurable privacy and activity display settings.
- Automatic server and Discord reconnection.
- Desktop graphical user interface.
- System tray integration.
- Command-line interface for advanced users.
- Windows, macOS, and Linux support.

## How It Works

BookOrbit RPC uses your BookOrbit server as the central source of reading activity.

```text
Apogee (iOS) ──┐
               │
Kobo Reader ───┼──> BookOrbit Server
               │           │
Web Reader ────┘           │
                           ▼
                    BookOrbit RPC
                           │
                           ▼
                    Discord Client
```

BookOrbit RPC periodically checks your BookOrbit server for recent reading progress and updates your Discord Rich Presence accordingly.

No additional software is required on your Kobo or iOS device beyond your existing BookOrbit-compatible reading setup.

> [!NOTE]
> Reading activity depends on how frequently your reading client synchronizes progress with BookOrbit. Updates may not appear in Discord immediately.

## Requirements

- A running BookOrbit server.
- A BookOrbit API key or supported authentication method.
- The Discord desktop application.
- Discord [Activity Sharing](https://support.discord.com/hc/en-us/articles/7931156448919-Activity-Sharing-on-Discord-FAQ) enabled.
- A computer running BookOrbit RPC with access to your BookOrbit server.

BookOrbit RPC does not require your Discord user token.

Your BookOrbit server does not need to be publicly accessible, provided your computer can communicate with it.

## Installation

### Desktop GUI

Standalone executables are planned for the following platforms:

| Platform | Planned Distribution |
| :--- | :--- |
| Windows | Executable / Installer |
| macOS | Application Bundle |
| Linux | AppImage |

Prebuilt applications will be distributed through GitHub Releases once the project is ready for its initial release.

### Running from Source

During development, BookOrbit RPC can be built and tested using the [uv](https://docs.astral.sh/uv/getting-started/installation/) Python package manager.

Install uv by following its official installation instructions.

Clone your BookOrbit RPC repository and navigate to its directory.

```bash
cd bookorbit-rpc
uv sync --all-extras
```

The application entry point and standalone build instructions will be finalized as the project develops.

## Configuration

BookOrbit RPC is intended to support both local and remote BookOrbit installations.

Example server addresses:

```text
http://192.168.1.100:8080
https://books.example.com
```

Use the actual address and port configured for your BookOrbit installation.

### Authentication

BookOrbit RPC is designed to authenticate using a BookOrbit API key.

Use a dedicated API key with the minimum permissions required to retrieve book metadata and reading progress, where supported.

Never share your API key publicly or include it in GitHub issues, screenshots, or configuration files committed to version control.

### Rich Presence

The following information is intended to be available in your Discord activity:

- Book title
- Author
- Book cover
- Reading progress
- Reading session duration, where detectable
- Current reading device, where available

Individual display options are planned to allow users to control which information is shared.

### Book Covers

BookOrbit RPC aims to display cover artwork associated with your currently reading book.

Discord may require externally hosted cover images to be publicly accessible over HTTPS.

For locally hosted BookOrbit servers, optional public book metadata providers, such as [Open Library](https://openlibrary.org/), may be supported as a fallback.

A generic BookOrbit RPC image can be used when cover artwork is unavailable.

You should not expose your private BookOrbit server to the internet solely to display book covers.

### Configuration Options

The following configuration options are proposed. Names, defaults, and availability may change during development.

| Key | Proposed Default | Description |
| :--- | :--- | :--- |
| `BOOKORBIT_HOST` | — | BookOrbit server address. |
| `BOOKORBIT_API_KEY` | — | API key used to authenticate with BookOrbit. |
| `BOOKORBIT_USERNAME` | — | BookOrbit user whose reading activity is displayed, if required. |
| `POLLING_RATE` | `30` | Interval in seconds between reading activity checks. |
| `INACTIVITY_TIMEOUT` | `900` | Time in seconds before clearing inactive reading activity. |
| `SHOW_BOOK_TITLE` | `true` | Displays the current book title. |
| `SHOW_AUTHOR` | `true` | Displays the book author. |
| `SHOW_BOOK_COVER` | `true` | Displays book cover artwork. |
| `SHOW_READING_PROGRESS` | `true` | Displays reading progress as a percentage. |
| `SHOW_READING_DEVICE` | `false` | Displays the reading device when available. |
| `SHOW_ELAPSED_TIME` | `false` | Displays estimated reading session duration. |
| `SHOW_BOOKORBIT_LOGO` | `true` | Displays a small application logo alongside the cover artwork. |
| `SHOW_SERVER_NAME` | `false` | Displays the BookOrbit server name, when available. |
| `SHOW_GENERIC_STATUS` | `false` | Displays a generic reading status without revealing book details. |
| `USE_OPENLIBRARY` | `false` | Enables Open Library as an optional cover artwork provider. |
| `LOG_LEVEL` | `INFO` | Console logging verbosity. |
| `LOG_LEVEL_FILE` | `DEBUG` | File logging verbosity. |
| `LOG_MAX_BYTES` | `5242880` | Maximum log file size before rotation. |
| `LOG_MAX_FILES` | `3` | Maximum number of retained log files. |
| `DISCORD_CLIENT_ID` | — | Discord application client ID used for Rich Presence. |

## Supported Reading Clients

BookOrbit RPC is designed to work independently of the device used for reading, provided reading progress is synchronized with BookOrbit.

| Client | Intended Support |
| :--- | :--- |
| BookOrbit Web Reader | Planned |
| Apogee for iOS | Planned |
| Kobo via BookOrbit Sync | Planned |
| Other BookOrbit-compatible clients | Dependent on progress synchronization |

BookOrbit RPC does not communicate directly with your reading devices.

## CLI Usage

A command-line interface is planned for users who prefer running BookOrbit RPC without the graphical interface.

The intended command-line options are:

```text
usage: bookorbit-rpc [-h] [-i PATH] [-l PATH] [-o KEY=VALUE] [--version]

options:
  -h, --help            Show help and exit
  -i, --ini-path PATH   Path to configuration file
  -l, --log-path PATH   Path to log file
  -o, --override KEY=VALUE
                        Override a configuration option
  --version             Show program version and exit
```

Configuration and log files are intended to use the following platform-specific directories:

- Windows: `%AppData%\BookOrbit RPC`
- macOS: `~/Library/Application Support/BookOrbit RPC`
- Linux: `~/.config/bookorbit-rpc`

> [!NOTE]
> CLI mode still requires a compatible running Discord desktop client. Running without the BookOrbit RPC GUI does not remove this requirement.

## Building from Source

BookOrbit RPC inherits its Python development and packaging workflow from Jellyfin-RPC.

1. Install the [uv](https://docs.astral.sh/uv/getting-started/installation/) package manager.

2. Clone your BookOrbit RPC repository.

3. Install project dependencies.

   ```bash
   uv sync --all-extras
   ```

4. Build the standalone executable using PyInstaller, once the packaging configuration has been adapted.

   ```bash
   uv run --all-extras pyinstaller main.spec
   ```

Build instructions may change as platform-specific packaging is implemented.

## Troubleshooting

### Discord activity is not displayed

Make sure that:

- The Discord desktop application is running.
- Activity Sharing is enabled in Discord.
- BookOrbit RPC can connect to your BookOrbit server.
- Your API key is valid.
- Your reading progress has recently synchronized with BookOrbit.

### Reading progress is not updating

Check whether the latest reading progress is visible directly in BookOrbit.

If BookOrbit has not received updated progress from your reading device, BookOrbit RPC cannot display the updated information.

### Book covers are not displayed

Cover artwork stored on a private server may not be accessible to Discord.

Depending on the available configuration options, a public metadata provider or generic application image may be used instead.

### Reporting Issues

When reporting an issue, include:

- Your operating system.
- Your BookOrbit version.
- Your BookOrbit RPC version.
- The reading client you are using.
- A description of the problem.
- Relevant log output, if available.

Remove all API keys, authentication tokens, private server addresses, and other sensitive information before sharing logs.

## Privacy & Security

BookOrbit RPC is designed to run locally on your computer.

- No Discord user token is required.
- Authentication with BookOrbit should use the minimum necessary permissions.
- Reading information displayed through Discord is subject to your Discord activity privacy settings.
- Optional external cover artwork providers may receive book metadata when enabled.
- Sensitive configuration information should never be committed to version control.

Users should be able to disable individual Rich Presence fields or use a generic reading status.

## Contributing

Contributions, suggestions, bug reports, and feature requests are welcome.

Please review the [Contributing Guidelines](CONTRIBUTING.md) before submitting a pull request.

## Acknowledgements

BookOrbit RPC is derived from [Jellyfin-RPC](https://github.com/kennethsible/jellyfin-rpc), originally developed by [kennethsible](https://github.com/kennethsible) and its contributors.

Special thanks to:

- The Jellyfin-RPC developers for providing the foundation of this project.
- The BookOrbit developers for their self-hosted reading platform.
- The Apogee developers.
- The open-source community and project contributors.

## License

BookOrbit RPC is licensed under the [MIT License](LICENSE).

The original Jellyfin-RPC copyright and license notices are retained in accordance with its MIT License.

## Disclaimer

BookOrbit RPC is an independent, unofficial community project.

It is not affiliated with, endorsed by, or officially supported by BookOrbit, Discord, Kobo, Apogee, or Jellyfin.

All trademarks and brand names belong to their respective owners.
