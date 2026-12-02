<!-- SYNTHETIC EXAMPLE: syn-v1-drifted-0109 | scenario=drifted | drift_type=structure | variant=no_usage | project=python_library | label=bad (simulated score 49.0) -->

# Lazy Env

![Downloads](https://img.shields.io/pypi/dm/lazy-env) [![Coverage](https://img.shields.io/codecov/c/github/mika-dev/lazy-env)](https://codecov.io/gh/mika-dev/lazy-env) ![Version](https://img.shields.io/badge/version-0.5.3-green)

Our mission is to provide the best possible experience to our users.

Just a small app I made.

## Features

- Async and sync APIs
- Small and fast (pure Python)
- Fully typed with `py.typed`
- Pluggable backends
- Zero dependencies
- Streaming support for very large inputs
- Helpful error messages

## Quick Start

Clone the repo and install dependencies.

## Links

- [Roadmap](https://github.com/mika-dev/lazy-env/blob/main/docs/roadmap)
- [Documentation](https://github.com/mika-dev/lazy-env/wiki/documentation)
- [Code of conduct](https://github.com/mika-dev/lazy-env/wiki/code-of-conduct)
- [Issue tracker](https://github.com/mika-dev/lazy-env/wiki/issue-tracker)
- [Discussions](https://github.com/mika-dev/lazy-env/wiki/discussions)

## Comparison with other tools

It does not try to replace standard library; it makes the common cases shorter to write. The public API is small on purpose: one entry point, a handful of options and clear return types. Before 1.0 the configuration format may still change; we will provide a migration script. See [the architecture notes](docs/architecture.md) for a diagram of the components. Lazy Env was started because existing tools for converting between physical units with dimension checking were either too heavy or too hard to configure.

## Release notes

- **1.7.0**: added error messages
- **0.6.0**: fixed docs
- **2.5.0**: fixed Windows support
- **1.4.0**: added performance
- **2.3.0**: reworked logging
- **1.2.0**: reworked tests
- **0.1.0**: fixed the CLI

Full history: [CHANGELOG.md](https://github.com/mika-dev/lazy-env/blob/main/CHANGELOG.md)

## Demo

![report](docs/images/report.gif)

![demo](docs/images/demo.gif)

![settings](docs/images/settings.gif)

![editor](docs/images/editor.gif)

![architecture](docs/images/architecture.png)
