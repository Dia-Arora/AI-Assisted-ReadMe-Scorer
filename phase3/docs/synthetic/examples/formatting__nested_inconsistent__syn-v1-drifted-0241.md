<!-- SYNTHETIC EXAMPLE: syn-v1-drifted-0241 | scenario=drifted | drift_type=formatting | variant=nested_inconsistent | project=python_library | label=good (simulated score 73.0) -->

# Smartgraph2

![Version](https://img.shields.io/badge/version-0.11.9-green) ![License](https://img.shields.io/badge/license-MIT-blue)

👋 Welcome! Smartgraph2 helps service owners with structured JSON logging with request context.

Under the hood it uses standard library. Feedback and issues are very welcome.

#### Contents

+ [Installation](#installation)
* [Usage](#usage)
- [Requirements](#requirements)
    * [Deployment](#deployment)
    * [Project Structure](#project_structure)
+ [Testing](#testing)

Dependencies
============

  - Python 3.9+
    * standard library

### Example ###

```python
from smartgraph2 import Smartgraph2

smartg = Smartgraph2(strict=True)
result = smartg.validate("data/input.csv")
print(result)
```

`validate()` returns a result object; see the docs for all options.

## Project structure

```text
smartgraph2/
├── src/
├── tests/
├── configs/
├── notebooks/
└── README.md
```

**Install**

Requires Python 3.9+.

```bash
pip install smartgraph2
```

Or from source:

```bash
git clone https://github.com/hanna-s/smartgraph2.git
cd smartgraph2
pip install -e ".[dev]"
```

### Tests ###

```bash
pytest -q
```

CI runs the same command on every pull request.

### Running with Docker ###

Deployed automatically to Fly.io from `main` (see `.github/workflows/deploy.yml`).

### Example: in a script

Configuration is validated at start-up, and invalid values stop the program with a clear message.

```python
from smartgraph2 import Smartgraph2

smartg = Smartgraph2(strict=True)
result = smartg.run("data/input.csv")
print(result)
```

`run()` returns a result object; see the docs for all options.

#### Limitations

Network calls are retried with exponential backoff and time out after 5 seconds by default. The works on python 3.9-3.13 feature was added after feedback from service owners. State is kept in plain JSON files, which makes backups and migrations straightforward. Configuration is validated at start-up, and invalid values stop the program with a clear message.

Network calls are retried with exponential backoff and time out after 10 seconds by default. The project follows semantic versioning; breaking changes are listed in the changelog. All settings have sensible defaults, so the first run needs no configuration at all.

Compared with similar tools, Smartgraph2 focuses on predictable behaviour rather than on the longest feature list. Plugins are discovered through entry points, so third-party extensions need no changes here. If you only need the command line, the optional dependencies can be skipped. The project follows semantic versioning; breaking changes are listed in the changelog. Each component can be tested in isolation; the test suite runs in about 30 seconds.

**Design decisions**

Large inputs are split into batches of 100 items, which keeps latency low under load. There is no telemetry; nothing leaves your machine unless you configure an external service. The public API is small on purpose: one entry point, a handful of options and clear return types.

How it works
============

It does not try to replace standard library; it makes the common cases shorter to write. The public API is small on purpose: one entry point, a handful of options and clear return types.

Documentation
=============

- [Security policy](https://github.com/hanna-s/smartgraph2/blob/main/docs/security-policy)
+ [Conference talk (video)](https://github.com/hanna-s/smartgraph2/wiki/conference-talk-video)
- [Design document](https://github.com/hanna-s/smartgraph2/wiki/design-document)
* [Examples repository](https://github.com/hanna-s/smartgraph2/blob/main/docs/examples-repository)

#### Getting help

  - Questions: [GitHub Discussions](https://github.com/hanna-s/smartgraph2/discussions)
    * Bugs: [issue tracker](https://github.com/hanna-s/smartgraph2/issues)
* Chat: [Discord](https://discord.gg/smartgra)
+ Email: maintainers@smartgraph2.dev

#### Feature details

    * **Small and fast (pure Python)**: A longer walkthrough is available in [the tutorial](docs/tutorial.md).
+ **Pluggable backends**: It does not try to replace standard library; it makes the common cases shorter to write.
- **Thread-safe**: If you only need the command line, the optional dependencies can be skipped.
+ **Works on Python 3.9-3.13**: Before 1.0 the configuration format may still change; we will provide a migration script.

Limitations
===========

The data model has three main objects: projects, runs and results. Each run belongs to one project. Before 1.0 the configuration format may still change; we will provide a migration script.

The public API is small on purpose: one entry point, a handful of options and clear return types. The core is a small python module; everything else is optional and can be switched off. Inputs are processed in a streaming fashion, so memory use stays flat even for large inputs.

### Example: custom plugins

Smartgraph2 was started because existing tools for structured JSON logging with request context were either too heavy or too hard to configure.

```python
from smartgraph2 import Smartgraph2

smartg = Smartgraph2(strict=True)
result = smartg.summarize("data/input.csv")
print(result)
```

`summarize()` returns a result object; see the docs for all options.

### Example: error handling

Errors are reported with the file, line and a suggestion on how to fix them.

```python
from smartgraph2 import Smartgraph2

smartg = Smartgraph2(strict=True)
result = smartg.validate("data/input.csv")
print(result)
```

`validate()` returns a result object; see the docs for all options.

#### Changelog

* **1.7.0**: reworked error messages
+ **1.6.0**: improved the CLI
- **0.5.0**: fixed the CLI
* **1.4.0**: fixed configuration loading
    * **2.3.0**: reworked error messages
* **0.2.0**: reworked docs
- **2.1.0**: improved docs

Full history: [CHANGELOG.md](https://github.com/hanna-s/smartgraph2/blob/main/CHANGELOG.md)

Design decisions
================

Known limitation: very large inputs (over 4 GB) are not supported yet. Windows is supported, but file watching is slower there because of how the OS reports changes. Configuration is validated at start-up, and invalid values stop the program with a clear message. A longer walkthrough is available in [the tutorial](docs/tutorial.md). Inputs are processed in a streaming fashion, so memory use stays flat even for large inputs.

Before 1.0 the configuration format may still change; we will provide a migration script. Each component can be tested in isolation; the test suite runs in about 5 seconds. Known limitation: very large inputs (over 2 GB) are not supported yet. Inputs are processed in a streaming fashion, so memory use stays flat even for large inputs.

#### 🤝 Contributing

Pull requests are welcome. For major changes, please open an issue first to discuss what you would like to change.

License
=======

This project is licensed under the MIT License - see [LICENSE](LICENSE).

Questions? Open an issue at https://github.com/hanna-s/smartgraph2/issues.

### Notes
#### Platform notes
##### Linux
Works out of the box.
##### macOS
Install the Xcode command-line tools first.
###### Apple Silicon
Use the arm64 build.
