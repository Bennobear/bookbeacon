# BookBeacon migration and release checklist

BookBeacon replaces the application name BookOrbit RPC, not the BookOrbit reading-server provider. The project version stays at 0.2.2 until the maintainer chooses the next release version. Dependency constraints and versions are unchanged.

## Local development

- Quit the old application, including its tray process, before launching the new application.
- Run `uv sync --locked --all-extras` to refresh the environment after the distribution rename. The new entry points are `bookbeacon` and `bookbeacon-gui`; old commands and Python import paths are not aliases.
- Run `./check.ps1 -Fix -Run` on Windows. Do not publish until checks and platform builds pass.
- Existing provider keys, credential environment variables and provider IDs are unchanged. `BOOKBEACON_API_DEBUG` is the new debug flag; the old `BOOKORBIT_RPC_API_DEBUG` is accepted if the new variable is unset.

## Settings and startup

On default-path loads, if no new INI exists, BookBeacon reads the old default INI in `%AppData%/BookOrbit RPC`, `~/Library/Application Support/BookOrbit RPC`, or `$XDG_CONFIG_HOME/bookorbit-rpc` (default `~/.config/bookorbit-rpc`). Saving from the GUI writes the new default INI; existing files are not deleted or overwritten. A custom `--ini-path` remains explicit. Old logs are not migrated.

On Windows, if startup was enabled in the previous application, disable and re-enable the BookBeacon startup checkbox to replace the old Run registry entry with the new command. The new checkbox recognizes an old entry, and explicitly disabling startup removes both names. Close the old version before upgrading; its separate instance lock is not shared with BookBeacon.

The Windows installer AppId and macOS bundle identifier are deliberately retained for upgrade identity. The Windows installer removes the old executable from the selected install directory; existing shortcuts with the old name may need removal and pinned taskbar shortcuts may need repinning. Test an upgrade from the prior installer in a disposable Windows environment before publishing. On macOS, the renamed bundle may coexist with the old one; remove the old app after checking migration. Do not delete the old configuration directory until migration is verified.

## External actions (maintainer)

1. Rename the existing GitHub repository to `Bennobear/bookbeacon` (do not create a replacement repository if retaining history and releases is desired). Update local remote using `git remote set-url origin https://github.com/Bennobear/bookbeacon.git`. Verify repository name availability, branch protection, secrets and old release redirects.
2. In the Discord Developer Portal, rename the existing application with client ID `1580947006157881416` to **BookBeacon**. Keep the existing registered `bookorbit_rpc` Rich Presence asset key and logo. The new GUI alone cannot change Discord's displayed application name. If creating a different Discord application instead, its ID and uploaded asset key must be configured accordingly.
3. Build all platform packages using the updated workflow and inspect the names, startup behavior, icons, executable and update metadata. Preserve the existing installer AppId and bundle identifier unless a deliberate clean-break migration is chosen.
4. Select a new version, update the package, fallback version, installer default and lockfile consistently, and tag only after tests pass. Do not republish v0.2.2 under the new asset names.
5. Publish the new `BookBeacon-<version>-<platform>` release assets. The Homebrew workflow generates `Casks/bookbeacon.rb` in the existing tap. It expects new asset names; do not run it against the old release. After the new cask is available, plan a cask migration/retirement of `bookorbit-rpc.rb` in the separate tap, preserving old users' access until migration is communicated. The tap repository is not in this checkout.
6. Replace the legacy GUI and Discord screenshots with genuine captures of BookBeacon after renaming the Discord application. Old captures remain in `images/docs` as historical assets and are not displayed in the new README.

## Intentional legacy identifiers

- `bookorbit` provider ID, adapter modules/classes, API routes and provider credentials.
- Existing Discord application ID and its `bookorbit_rpc` image asset key.
- Legacy INI path and startup/debug names used for migration.
- Existing installer AppId, macOS bundle identifier and old executable cleanup entry.
- Historical screenshots, existing logo artwork, copyright and attribution.

No new provider or metadata lookup feature is part of this rebrand.
