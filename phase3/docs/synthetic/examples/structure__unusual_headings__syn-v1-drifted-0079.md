<!-- SYNTHETIC EXAMPLE: syn-v1-drifted-0079 | scenario=drifted | drift_type=structure | variant=unusual_headings | project=python_library | label=good (simulated score 72.0) -->

# PycacheX

[![Coverage](https://img.shields.io/codecov/c/github/jlopez/pycache-x)](https://codecov.io/gh/jlopez/pycache-x)

🚀 PycacheX is the fastest way to handle hashing files and directories quickly for change detection. Made for build-tool authors.

It is built with standard library. The goal is to keep it small and easy to read.

## Prerequisites and build

```bash
pip install pycache-x
```

#### Running it

```python
from pycache_x import PycacheX

pycach = PycacheX(strict=True)
result = pycach.validate("data/input.csv")
print(result)
```

`validate()` returns a result object; see the docs for all options.

## API Reference

Main entry points:

- `PycacheX`: the main class
- `validate()`: runs the operation
- `configure()`: sets global options

### Example: in a script

Network calls are retried with exponential backoff and time out after 20 seconds by default.

```python
from pycache_x import PycacheX

pycach = PycacheX(strict=True)
result = pycach.fetch("data/input.csv")
print(result)
```

`fetch()` returns a result object; see the docs for all options.

## Capabilities

- **Helpful error messages**: Plugins are discovered through entry points, so third-party extensions need no changes here.
- **Small and fast (pure Python)**: Most of the heavy lifting is done by standard library. PycacheX adds a thin layer for configuration, logging and error reporting.
- **Thread-safe**: Most of the heavy lifting is done by standard library. PycacheX adds a thin layer for configuration, logging and error reporting.
- **Zero dependencies**: Configuration is validated at start-up, and invalid values stop the program with a clear message.
- **Works on Python 3.9-3.13**: PycacheX was started because existing tools for hashing files and directories quickly for change detection were either too heavy or too hard to configure.
- **Streaming support for very large inputs**: The 100% test coverage feature was added after feedback from build-tool authors.
- **Fully typed with `py.typed`**: Each component can be tested in isolation; the test suite runs in about 60 seconds.
- **100% test coverage**: The project follows semantic versioning; breaking changes are listed in the changelog.

#### Resources

- [Changelog](https://github.com/jlopez/pycache-x/blob/main/docs/changelog)
- [API reference](https://github.com/jlopez/pycache-x/blob/main/docs/api-reference)
- [Security policy](https://github.com/jlopez/pycache-x/wiki/security-policy)
- [Issue tracker](https://github.com/jlopez/pycache-x/wiki/issue-tracker)
- [Roadmap](https://github.com/jlopez/pycache-x/wiki/roadmap)
- [Discussions](https://github.com/jlopez/pycache-x/wiki/discussions)

#### Release notes

- **0.7.0**: reworked logging
- **0.6.0**: reworked tests
- **0.5.0**: fixed logging
- **1.4.0**: reworked logging
- **0.3.0**: fixed tests
- **1.2.0**: improved tests
- **1.1.0**: reworked Windows support

Full history: [CHANGELOG.md](https://github.com/jlopez/pycache-x/blob/main/CHANGELOG.md)

#### Overview

Compared with similar tools, PycacheX focuses on predictable behaviour rather than on the longest feature list. Large inputs are split into batches of 500 items, which keeps latency low under load. Most of the heavy lifting is done by standard library. PycacheX adds a thin layer for configuration, logging and error reporting. The 100% test coverage feature was added after feedback from build-tool authors.

There is no telemetry; nothing leaves your machine unless you configure an external service. The data model has three main objects: projects, runs and results. Each run belongs to one project. State is kept in plain JSON files, which makes backups and migrations straightforward. See [the architecture notes](docs/architecture.md) for a diagram of the components.

### Example: in CI

The public API is small on purpose: one entry point, a handful of options and clear return types.

```python
from pycache_x import PycacheX

pycach = PycacheX(strict=True)
result = pycach.export("data/input.csv")
print(result)
```

`export()` returns a result object; see the docs for all options.

##### Screenshots

![demo](docs/images/demo.gif)

![overview](docs/images/overview.gif)

![report](docs/images/report.jpg)

![mobile](docs/images/mobile.gif)

![architecture](docs/images/architecture.png)

##### Background

The data model has three main objects: projects, runs and results. Each run belongs to one project. See [the architecture notes](docs/architecture.md) for a diagram of the components. The public API is small on purpose: one entry point, a handful of options and clear return types. The project follows semantic versioning; breaking changes are listed in the changelog.

## TODO

- [ ] Windows support
- [ ] Export to PDF
- [x] Mobile layout

#### Contributing

We are passionate about quality, performance and user satisfaction.

Pull requests are welcome. For major changes, please open an issue first to discuss what you would like to change.

##### License

It is a modern, innovative and next-generation solution. This is a very useful and important project with many benefits. The project is constantly evolving and improving every day. We are passionate about quality, performance and user satisfaction.

[GPL-3.0](LICENSE)

Questions? Open an issue at https://github.com/jlopez/pycache-x/issues.
