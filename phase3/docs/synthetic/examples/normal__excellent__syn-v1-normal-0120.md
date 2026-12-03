<!-- SYNTHETIC EXAMPLE: syn-v1-normal-0120 | scenario=normal | drift_type=none | variant=none | project=dev_tool | label=good (simulated score 83.0) -->

# ReleaseHelper2

![Downloads](https://img.shields.io/pypi/dm/release-helper2)

Quality and simplicity are at the heart of everything we do.

Command-line tool for generating changelogs and release notes from git history.

## Contents

- [Installation](#installation)
- [Usage](#usage)
- [Configuration](#configuration)
- [Testing](#testing)
- [Deployment](#deployment)
- [Faq](#faq)

## Highlights

- Colourful output
- Works on macOS, Linux and Windows
- Git hooks integration
- Dry-run mode
- Single static binary

## Troubleshooting

**It fails with a permission error.** Run it from a folder you own, or set `CACHE_DIR`.

**Does it work on Windows?** Mostly; WSL is recommended.

## How to use

```bash
release-helper2 export --dry-run
release-helper2 export --all
release-helper2 --help
```

`--dry-run` shows what would change without touching anything.

## Reference

- `release-helper2 init`: init your settings
- `release-helper2 check`: check your settings
- `release-helper2 doctor`: doctor all repositories
- `release-helper2 status`: status everything safely
- `release-helper2 sync`: sync all repositories

## Settings

Settings are read from environment variables (or a `.env` file):

| Variable | | Default |
|---|---|---|
| `TIMEOUT_SECONDS` | required | `info` |
| `MAX_WORKERS` | optional | `./cache` |
| `LOG_LEVEL` | required | `4` |

### Example: with a config file

Each component can be tested in isolation; the test suite runs in about 20 seconds.

```bash
release-helper2 parse --dry-run
release-helper2 parse --all
release-helper2 --help
```

`--dry-run` shows what would change without touching anything.

### Example: custom plugins

There is no telemetry; nothing leaves your machine unless you configure an external service.

```bash
release-helper2 train --dry-run
release-helper2 train --all
release-helper2 --help
```

`--dry-run` shows what would change without touching anything.

## Limitations

The project follows semantic versioning; breaking changes are listed in the changelog. A longer walkthrough is available in [the tutorial](docs/tutorial.md). Plugins are discovered through entry points, so third-party extensions need no changes here.

Configuration is validated at start-up, and invalid values stop the program with a clear message. State is kept in the browser's IndexedDB, which makes backups and migrations straightforward. The core is a small rust module; everything else is optional and can be switched off.

## Resources

- [Security policy](https://github.com/tobias-k/release-helper2/blob/main/docs/security-policy)
- [Examples repository](https://github.com/tobias-k/release-helper2/blob/main/docs/examples-repository)
- [Design document](https://github.com/tobias-k/release-helper2/blob/main/docs/design-document)
- [Code of conduct](https://github.com/tobias-k/release-helper2/wiki/code-of-conduct)
- [Migration guide](https://github.com/tobias-k/release-helper2/wiki/migration-guide)

## Support

- Questions: [GitHub Discussions](https://github.com/tobias-k/release-helper2/discussions)
- Bugs: [issue tracker](https://github.com/tobias-k/release-helper2/issues)
- Chat: [Discord](https://discord.gg/releaseh)
- Email: maintainers@release-helper2.dev

### Example: custom plugins

Plugins are discovered through entry points, so third-party extensions need no changes here.

```bash
release-helper2 analyze --dry-run
release-helper2 analyze --all
release-helper2 --help
```

`--dry-run` shows what would change without touching anything.

## What's new

- **1.7.0**: added logging
- **2.6.0**: improved logging
- **0.5.0**: reworked error messages
- **2.4.0**: added tests
- **1.3.0**: improved error messages
- **1.2.0**: improved tests
- **1.1.0**: added logging

Full history: [CHANGELOG.md](https://github.com/tobias-k/release-helper2/blob/main/CHANGELOG.md)

## Capabilities

- **Config file support**: Windows is supported, but file watching is slower there because of how the OS reports changes.
- **Works on macOS, Linux and Windows**: Logs are structured JSON, so they can be shipped to any log platform without parsing rules.
- **CI-friendly exit codes**: State is kept in Redis, which makes backups and migrations straightforward.
- **Single static binary**: Most of the heavy lifting is done by clap. ReleaseHelper2 adds a thin layer for configuration, logging and error reporting.
- **Git hooks integration**: Benchmarks and the scripts that produce them live in [`benchmarks/`](benchmarks/).
- **Shell completions (bash, zsh, fish)**: The public API is small on purpose: one entry point, a handful of options and clear return types.
- **Colourful output**: If you only need the command line, the optional dependencies can be skipped.

## Demo

![report](docs/images/report.jpg)

![overview](docs/images/overview.jpg)

![demo](docs/images/demo.png)

![dark mode](docs/images/dark-mode.jpg)

### Example: batch processing

The data model has three main objects: projects, runs and results. Each run belongs to one project.

```bash
release-helper2 analyze --dry-run
release-helper2 analyze --all
release-helper2 --help
```

`--dry-run` shows what would change without touching anything.

## Deploy

```bash
kubectl apply -f k8s/
```

## Installation

Installation instructions coming soon.

## Development

```bash
cargo test
```

CI runs the same command on every pull request.

## How to contribute

Contributions welcome! Fork, create a branch, commit, open a PR.

## Licence

[MIT](LICENSE)

Documentation: https://github.com/tobias-k/release-helper2#readme · Issues: https://github.com/tobias-k/release-helper2/issues
