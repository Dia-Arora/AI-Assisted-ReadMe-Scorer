<!-- SYNTHETIC EXAMPLE: syn-v1-normal-0253 | scenario=normal | drift_type=none | variant=none | project=dev_tool | label=good (simulated score 68.0) -->

# GitPilot

GitPilot is a little command-line tool I built for checking that your local environment matches the project's requirements. If you're one of the new contributors out there, it might save you some time.

It is built with clap, tokio. The goal is to keep it small and easy to read.

The possibilities are endless and the future is bright. We are passionate about quality, performance and user satisfaction.

## Dependencies

- Rust 1.78+
- clap

## Feature details

- **Single static binary**: We measured the main operations on a laptop (Apple M2, 16 GB); typical runs finish in 40 ms.
- **Colourful output**: Benchmarks and the scripts that produce them live in [`benchmarks/`](benchmarks/).
- **Dry-run mode**: Each component can be tested in isolation; the test suite runs in about 10 seconds.
- **CI-friendly exit codes**: Inputs are processed in a streaming fashion, so memory use stays flat even for large inputs.
- **Git hooks integration**: Plugins are discovered through entry points, so third-party extensions need no changes here.
- **Config file support**: Before 1.0 the configuration format may still change; we will provide a migration script.

## Community

- Questions: [GitHub Discussions](https://github.com/marco-r/git_pilot/discussions)
- Bugs: [issue tracker](https://github.com/marco-r/git_pilot/issues)
- Chat: [Discord](https://discord.gg/gitpilot)
- Email: maintainers@git-pilot.dev

## Changelog

- **0.6.0**: added configuration loading
- **0.5.0**: added configuration loading
- **2.4.0**: improved error messages
- **2.3.0**: improved logging
- **2.2.0**: added Windows support
- **1.1.0**: improved performance

Full history: [CHANGELOG.md](https://github.com/marco-r/git_pilot/blob/main/CHANGELOG.md)

## How it works

If you only need the command line, the optional dependencies can be skipped. We measured the main operations on a laptop (Apple M2, 16 GB); typical runs finish in 300 ms. Before 1.0 the configuration format may still change; we will provide a migration script. GitPilot was started because existing tools for checking that your local environment matches the project's requirements were either too heavy or too hard to configure. A longer walkthrough is available in [the tutorial](docs/tutorial.md).

Configuration is validated at start-up, and invalid values stop the program with a clear message. All settings have sensible defaults, so the first run needs no configuration at all.

## Gallery

![settings](docs/images/settings.gif)

![mobile](docs/images/mobile.jpg)

![overview](docs/images/overview.jpg)

![editor](docs/images/editor.jpg)

## Documentation

- [Roadmap](https://github.com/marco-r/git_pilot/blob/main/docs/roadmap)
- [Changelog](https://github.com/marco-r/git_pilot/wiki/changelog)
- [Security policy](https://github.com/marco-r/git_pilot/blob/main/docs/security-policy)
- [Examples repository](https://github.com/marco-r/git_pilot/blob/main/docs/examples-repository)

### Example: error handling

Known limitation: very large inputs (over 4 GB) are not supported yet.

```bash
git_pilot export --dry-run
git_pilot export --all
git_pilot --help
```

`--dry-run` shows what would change without touching anything.

## Install

Requires Rust 1.78+.

```bash
cargo install git_pilot
```

or with Homebrew:

```bash
brew install marco-r/tap/git_pilot
```

## Usage

```bash
git_pilot check --dry-run
git_pilot check --all
git_pilot --help
```

`--dry-run` shows what would change without touching anything.

## Folder structure

```text
git_pilot/
├── src/
├── tests/
├── docs/
└── README.md
```

## Configuration

Settings are read from environment variables (or a `.env` file):

| Variable | | Default |
|---|---|---|
| `MAX_WORKERS` | optional | `info` |
| `LOG_LEVEL` | optional | - |

## Roadmap

Everyone can benefit from using this project in many different ways. Quality and simplicity are at the heart of everything we do. Feel free to explore the repository and discover everything it offers.

- [ ] Plugin system
- [ ] Mobile layout
- [ ] Better docs

## Licence

This project is licensed under the MPL-2.0 License - see [LICENSE](LICENSE).
