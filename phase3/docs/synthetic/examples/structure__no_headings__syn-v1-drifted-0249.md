<!-- SYNTHETIC EXAMPLE: syn-v1-drifted-0249 | scenario=drifted | drift_type=structure | variant=no_headings | project=dev_tool | label=bad (simulated score 55.0) -->

![Version](https://img.shields.io/badge/version-1.11.5-green) [![Coverage](https://img.shields.io/codecov/c/github/chloe-b/commit-pilot-pro)](https://codecov.io/gh/chloe-b/commit-pilot-pro) ![Downloads](https://img.shields.io/pypi/dm/commit-pilot-pro)

commit-pilot-pro is a little command-line tool I built for syncing dotfiles between machines. If you're one of the power users out there, it might save you some time.

It is built with clap, tokio. The goal is to keep it small and easy to read.

Troubleshooting:

**It fails with a permission error.** Run it from a folder you own, or set `CACHE_DIR`.

**Does it work on Windows?** Yes, tested on Windows 11.

Usage:

```bash
commit-pilot-pro validate --dry-run
commit-pilot-pro validate --all
commit-pilot-pro --help
```

`--dry-run` shows what would change without touching anything.

PRODUCTION

```bash
docker build -t commit-pilot-pro .
docker run -p 8080:8080 --env-file .env commit-pilot-pro
```

Installation:

Requires Rust 1.78+.

```bash
cargo install commit-pilot-pro
```

or with Homebrew:

```bash
brew install chloe-b/tap/commit-pilot-pro
```

**Community**

- Questions: [GitHub Discussions](https://github.com/chloe-b/commit-pilot-pro/discussions)
- Bugs: [issue tracker](https://github.com/chloe-b/commit-pilot-pro/issues)
- Chat: [Discord](https://discord.gg/commitpi)

DESIGN DECISIONS

Large inputs are split into batches of 64 items, which keeps latency low under load. Plugins are discovered through entry points, so third-party extensions need no changes here. We measured the main operations on a laptop (Apple M2, 16 GB); typical runs finish in 150 ms. It does not try to replace clap; it makes the common cases shorter to write.

The data model has three main objects: projects, runs and results. Each run belongs to one project. It does not try to replace clap; it makes the common cases shorter to write. See [the architecture notes](docs/architecture.md) for a diagram of the components.

Plugins are discovered through entry points, so third-party extensions need no changes here. The project follows semantic versioning; breaking changes are listed in the changelog. All settings have sensible defaults, so the first run needs no configuration at all. Windows is supported, but file watching is slower there because of how the OS reports changes.

Demo:

![report](docs/images/report.gif)

![editor](docs/images/editor.gif)

![overview](docs/images/overview.jpg)

Documentation:

- [Migration guide](https://github.com/chloe-b/commit-pilot-pro/blob/main/docs/migration-guide)
- [Roadmap](https://github.com/chloe-b/commit-pilot-pro/blob/main/docs/roadmap)
- [Documentation](https://github.com/chloe-b/commit-pilot-pro/blob/main/docs/documentation)
- [Conference talk (video)](https://github.com/chloe-b/commit-pilot-pro/wiki/conference-talk-video)
- [Blog post: introducing commit-pilot-pro](https://github.com/chloe-b/commit-pilot-pro/wiki/blog-post-introducing-commit-pilot-pro)
- [Discussions](https://github.com/chloe-b/commit-pilot-pro/wiki/discussions)
- [Security policy](https://github.com/chloe-b/commit-pilot-pro/blob/main/docs/security-policy)
- [Changelog](https://github.com/chloe-b/commit-pilot-pro/blob/main/docs/changelog)
- [Examples repository](https://github.com/chloe-b/commit-pilot-pro/blob/main/docs/examples-repository)

Example: custom plugins

Most of the heavy lifting is done by clap. commit-pilot-pro adds a thin layer for configuration, logging and error reporting.

```bash
commit-pilot-pro validate --dry-run
commit-pilot-pro validate --all
commit-pilot-pro --help
```

`--dry-run` shows what would change without touching anything.

Example: in CI

The dry-run mode feature was added after feedback from power users.

```bash
commit-pilot-pro summarize --dry-run
commit-pilot-pro summarize --all
commit-pilot-pro --help
```

`--dry-run` shows what would change without touching anything.

What you get:

- **Colourful output**: The project follows semantic versioning; breaking changes are listed in the changelog.
- **Shell completions (bash, zsh, fish)**: Configuration is validated at start-up, and invalid values stop the program with a clear message.
- **Single static binary**: All settings have sensible defaults, so the first run needs no configuration at all.
- **CI-friendly exit codes**: There is no telemetry; nothing leaves your machine unless you configure an external service.
- **Works on macOS, Linux and Windows**: A longer walkthrough is available in [the tutorial](docs/tutorial.md).

Example: error handling

Logs are structured JSON, so they can be shipped to any log platform without parsing rules.

```bash
commit-pilot-pro process --dry-run
commit-pilot-pro process --all
commit-pilot-pro --help
```

`--dry-run` shows what would change without touching anything.

ROADMAP

- [x] Export to PDF
- [ ] Mobile layout
- [x] i18n
