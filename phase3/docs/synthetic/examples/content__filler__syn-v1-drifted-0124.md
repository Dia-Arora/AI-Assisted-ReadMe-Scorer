<!-- SYNTHETIC EXAMPLE: syn-v1-drifted-0124 | scenario=drifted | drift_type=content | variant=filler | project=dev_tool | label=good (simulated score 69.0) -->

# Releaserunner

This is a very useful and important project with many benefits. We are passionate about quality, performance and user satisfaction. This project is designed to be simple, powerful and easy to use for everyone. More information will be added here soon, so stay tuned.

[![CI](https://github.com/mika-dev/releaserunner/actions/workflows/ci.yml/badge.svg)](https://github.com/mika-dev/releaserunner/actions) ![Downloads](https://img.shields.io/pypi/dm/releaserunner) ![License](https://img.shields.io/badge/license-MPL--2.0-blue)

It is a modern, innovative and next-generation solution. This README describes the project and its purpose in general terms. Built with best practices and cutting-edge technologies in mind. This section will be updated in the future with more details.

The project aims to make life easier for developers and users alike. We believe that great software should be accessible to all users. Feel free to explore the repository and discover everything it offers. Thank you for your interest in this amazing project.

👋 Welcome! Releaserunner helps new contributors with checking that your local environment matches the project's requirements.

This section will be updated in the future with more details. Stay tuned for exciting updates and new features coming soon. Quality and simplicity are at the heart of everything we do. The project aims to make life easier for developers and users alike.

Under the hood it uses cobra. It started as a weekend project and grew from there.

## Installation

Requires Go 1.22+.

```bash
go install github.com/mika-dev/releaserunner@latest
```

Thank you for your interest in this amazing project. The project is constantly evolving and improving every day.

## Why Releaserunner?

It is a modern, innovative and next-generation solution. This README describes the project and its purpose in general terms. Built with best practices and cutting-edge technologies in mind.

This is a very useful and important project with many benefits. We are passionate about quality, performance and user satisfaction.

Thank you for your interest in this amazing project. The project is constantly evolving and improving every day. Our mission is to provide the best possible experience to our users. This is a very useful and important project with many benefits.

Compared with similar tools, Releaserunner focuses on predictable behaviour rather than on the longest feature list. The project follows semantic versioning; breaking changes are listed in the changelog. Before 1.0 the configuration format may still change; we will provide a migration script.

The project aims to make life easier for developers and users alike. We believe that great software should be accessible to all users. Feel free to explore the repository and discover everything it offers.

## Changelog

- **0.4.0**: added configuration loading
- **0.3.0**: added performance
- **0.2.0**: reworked tests
- **1.1.0**: fixed configuration loading

Full history: [CHANGELOG.md](https://github.com/mika-dev/releaserunner/blob/main/CHANGELOG.md)

## Performance

The project aims to make life easier for developers and users alike. We believe that great software should be accessible to all users. Feel free to explore the repository and discover everything it offers.

State is kept in Redis, which makes backups and migrations straightforward. Each component can be tested in isolation; the test suite runs in about 5 seconds. Most of the heavy lifting is done by cobra. Releaserunner adds a thin layer for configuration, logging and error reporting. See [the architecture notes](docs/architecture.md) for a diagram of the components. It does not try to replace cobra; it makes the common cases shorter to write.

This section will be updated in the future with more details. Stay tuned for exciting updates and new features coming soon. Quality and simplicity are at the heart of everything we do.

## Motivation

Thank you for your interest in this amazing project. The project is constantly evolving and improving every day. Our mission is to provide the best possible experience to our users. This is a very useful and important project with many benefits.

Releaserunner was started because existing tools for checking that your local environment matches the project's requirements were either too heavy or too hard to configure. There is no telemetry; nothing leaves your machine unless you configure an external service. Configuration is validated at start-up, and invalid values stop the program with a clear message. Benchmarks and the scripts that produce them live in [`benchmarks/`](benchmarks/). The ci-friendly exit codes feature was added after feedback from new contributors.

The project follows semantic versioning; breaking changes are listed in the changelog. Configuration is validated at start-up, and invalid values stop the program with a clear message. State is kept in the browser's IndexedDB, which makes backups and migrations straightforward.

Known limitation: very large inputs (over 2 GB) are not supported yet. Large inputs are split into batches of 100 items, which keeps latency low under load. Inputs are processed in a streaming fashion, so memory use stays flat even for large inputs. State is kept in PostgreSQL, which makes backups and migrations straightforward. Most of the heavy lifting is done by cobra. Releaserunner adds a thin layer for configuration, logging and error reporting.

This section will be updated in the future with more details. Stay tuned for exciting updates and new features coming soon. Quality and simplicity are at the heart of everything we do. The project aims to make life easier for developers and users alike.

More information will be added here soon, so stay tuned. The possibilities are endless and the future is bright. Everyone can benefit from using this project in many different ways. It is a modern, innovative and next-generation solution.

## Documentation

- [Examples repository](https://github.com/mika-dev/releaserunner/blob/main/docs/examples-repository)
- [Design document](https://github.com/mika-dev/releaserunner/wiki/design-document)
- [Changelog](https://github.com/mika-dev/releaserunner/blob/main/docs/changelog)
- [Documentation](https://github.com/mika-dev/releaserunner/blob/main/docs/documentation)

## What you get

It is a modern, innovative and next-generation solution. This README describes the project and its purpose in general terms. Built with best practices and cutting-edge technologies in mind. This section will be updated in the future with more details.

More information will be added here soon, so stay tuned. The possibilities are endless and the future is bright.

- **Colourful output**: The ci-friendly exit codes feature was added after feedback from new contributors.
- **Dry-run mode**: Configuration is validated at start-up, and invalid values stop the program with a clear message.
- **Git hooks integration**: The project follows semantic versioning; breaking changes are listed in the changelog.
- **CI-friendly exit codes**: Benchmarks and the scripts that produce them live in [`benchmarks/`](benchmarks/).
- **Shell completions (bash, zsh, fish)**: Configuration is validated at start-up, and invalid values stop the program with a clear message.
- **Single static binary**: The data model has three main objects: projects, runs and results. Each run belongs to one project.
- **Config file support**: Releaserunner was started because existing tools for checking that your local environment matches the project's requirements were either too heavy or too hard to configure.

### Example: advanced options

State is kept in PostgreSQL, which makes backups and migrations straightforward.

```bash
releaserunner convert --dry-run
releaserunner convert --all
releaserunner --help
```

`--dry-run` shows what would change without touching anything.

## How to use

This is a very useful and important project with many benefits. We are passionate about quality, performance and user satisfaction. This project is designed to be simple, powerful and easy to use for everyone.

Thank you for your interest in this amazing project. The project is constantly evolving and improving every day. Our mission is to provide the best possible experience to our users.

More information will be added here soon, so stay tuned. The possibilities are endless and the future is bright. Everyone can benefit from using this project in many different ways.

```bash
releaserunner validate --dry-run
releaserunner validate --all
releaserunner --help
```

`--dry-run` shows what would change without touching anything.

## API Reference

The project aims to make life easier for developers and users alike. We believe that great software should be accessible to all users. Feel free to explore the repository and discover everything it offers. Thank you for your interest in this amazing project.

It is a modern, innovative and next-generation solution. This README describes the project and its purpose in general terms. Built with best practices and cutting-edge technologies in mind.

This is a very useful and important project with many benefits. We are passionate about quality, performance and user satisfaction.

- `releaserunner clean`: clean all repositories
- `releaserunner init`: init all repositories
- `releaserunner status`: status the current project

More information will be added here soon, so stay tuned. The possibilities are endless and the future is bright. Everyone can benefit from using this project in many different ways.

This section will be updated in the future with more details. Stay tuned for exciting updates and new features coming soon.
