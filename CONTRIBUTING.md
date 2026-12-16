# Contributing to BookBeacon

Thank you for your interest in contributing to BookBeacon! Contributions are welcome, whether they involve bug fixes, new features, documentation, translations, or improvements to existing functionality.

BookBeacon is an independent, community-developed project derived from [Jellyfin-RPC](https://github.com/kennethsible/jellyfin-rpc).

## 1. Issues & Feature Requests

Before starting work on a contribution:

- Check existing issues and pull requests to avoid duplicate work.
- Open an issue to discuss major features, architectural changes, or significant improvements.
- Wait for maintainer approval before implementing major changes.
- Minor bug fixes, documentation improvements, and typo corrections may be submitted directly through a pull request.

## 2. AI-Assisted Contributions

AI-assisted development is welcome. Contributors may use AI tools for code generation, debugging, documentation, refactoring, and testing.

However, all contributions must meet the same quality standards, regardless of how they were created.

- Review and understand all code before submitting it.
- Verify that generated code behaves as intended.
- Disclose significant AI assistance in your pull request.
- Do not submit unreviewed or untested AI-generated changes.
- Never share API keys, credentials, or sensitive configuration data with AI tools.

Contributors remain responsible for their submissions, including their functionality, security, maintainability, and licensing compatibility.

## 3. Getting Started

This project uses [uv](https://docs.astral.sh/uv/getting-started/installation/) to manage its Python environment and dependencies.

### Fork and Clone

Fork the repository on GitHub and clone your fork locally:

```bash
git clone https://github.com/<your-username>/bookbeacon.git
cd bookbeacon
```

### Install Dependencies

```bash
uv sync --all-extras
```

### Create a Feature Branch

```bash
git checkout -b descriptive-branch-name
```

## 4. Testing

Before submitting changes, test them against a running instance of the affected provider and Discord desktop client where applicable.

Depending on the nature of your contribution, consider testing:

- Provider API authentication and connectivity.
- Book metadata and reading progress synchronization.
- Reading and listening activity synchronized through supported clients.
- Discord Rich Presence updates.
- Inactivity detection and presence clearing.
- Server disconnections and automatic reconnection.
- Application configuration and system tray functionality.

You are not required to own every supported reading device. Please indicate which environments and clients you tested in your pull request.

## 5. Code Standards & Quality Checks

Run the following quality checks locally before submitting a pull request.

### Formatting

```bash
uv run ruff format --check src/
```

### Linting

```bash
uv run ruff check src/
```

### Type Checking

```bash
uv run mypy src/
```

### Commit Guidelines

Keep commits focused, descriptive, and relevant to the contribution.

Conventional commit prefixes are encouraged:

- `feat:` New features
- `fix:` Bug fixes
- `docs:` Documentation changes
- `refactor:` Code restructuring
- `test:` Testing improvements
- `chore:` Maintenance tasks

Never commit personal API keys, credentials, private server URLs, or sensitive configuration files.

## 6. Submitting a Pull Request

When your changes are ready:

1. Push your feature branch to your fork.
2. Open a pull request targeting the `main` branch.
3. Link the relevant issue, if applicable.
4. Describe your changes and their purpose.
5. Explain how you tested your changes.
6. Disclose significant AI assistance, if applicable.
7. Include screenshots for visual or GUI changes.
8. Address maintainer feedback constructively.

Keep pull requests focused and avoid including unrelated changes.

## 7. Security

If you discover a security vulnerability, avoid disclosing sensitive details in a public issue. Contact the project maintainer privately where possible.

Never include credentials, authentication tokens, or sensitive user information in issues, logs, screenshots, or pull requests.

## 8. Licensing & Attribution

By contributing to BookBeacon, you agree that your contributions will be distributed under the project's MIT License.

BookBeacon is derived from Jellyfin-RPC. Original copyright notices and license terms must be preserved where applicable.

BookBeacon is an unofficial integration and is not affiliated with or endorsed by any supported server or Discord.

## 9. Community

Please be respectful, constructive, and welcoming to other contributors, regardless of their experience level.

Thank you for helping improve BookBeacon!
