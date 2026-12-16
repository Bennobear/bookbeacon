# Migrating from BookOrbit RPC to BookBeacon

BookBeacon is the successor to BookOrbit RPC. The BookOrbit reading-server provider remains supported alongside the other integrations.

## Upgrade and settings

Quit BookOrbit RPC completely, including its tray process, before starting BookBeacon. Existing provider IDs, server settings and credential environment variables are unchanged.

If no new default configuration exists, BookBeacon reads the previous default INI file. Saving settings creates the new INI without modifying the old file. A custom `--ini-path` remains explicit. Old logs are not migrated.

| Platform | Previous configuration directory | New configuration directory |
| --- | --- | --- |
| Windows | `%AppData%/BookOrbit RPC` | `%AppData%/BookBeacon` |
| macOS | `~/Library/Application Support/BookOrbit RPC` | `~/Library/Application Support/BookBeacon` |
| Linux | `$XDG_CONFIG_HOME/bookorbit-rpc` | `$XDG_CONFIG_HOME/bookbeacon` |

On Linux, if `XDG_CONFIG_HOME` is not set, both paths are relative to `~/.config`. The previous default filename is `bookorbit_rpc.ini`; the new filename is `bookbeacon.ini`.

## Startup and shortcuts

On Windows, if automatic startup was enabled, disable and re-enable the BookBeacon startup checkbox to replace the old registry entry. Old desktop or pinned shortcuts may need to be removed or recreated. On macOS, the renamed bundle may coexist with the old application; remove the old application after verifying migration.

Keep your old configuration directory until you have confirmed the new settings work. Do not run both applications simultaneously, since they use separate instance locks.

## Homebrew (macOS)

After the BookBeacon cask is published, quit the old application and run:

```bash
brew update
brew migrate --cask bennobear/tap/bookbeacon
brew upgrade --cask bennobear/tap/bookbeacon
```

If Homebrew already migrated the cask during `brew update`, the explicit migration is unnecessary. If migration fails, uninstall the installed old cask (without `--zap`) and install `bennobear/tap/bookbeacon`. Keep the old configuration directory until you verify your settings. Remove any remaining old application bundle only after confirming the new application works.

## Command-line changes

The new entry points are `bookbeacon` and `bookbeacon-gui`. The old commands and Python import paths are not aliases. For source installations, run `uv sync --locked --all-extras` to refresh the environment after upgrading.

The API debugging flag is `BOOKBEACON_API_DEBUG`. The old `BOOKORBIT_RPC_API_DEBUG` is still accepted when the new variable is unset.

See the [README](../README.md) for current installation and configuration instructions.
