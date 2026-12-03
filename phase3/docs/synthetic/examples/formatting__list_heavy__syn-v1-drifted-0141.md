<!-- SYNTHETIC EXAMPLE: syn-v1-drifted-0141 | scenario=drifted | drift_type=formatting | variant=list_heavy | project=web_app | label=bad (simulated score 54.0) -->

# habitjournal

Awesome tool for everyone.

![screenshot](docs/screenshot.png)

## Examples

After starting the server, open http://localhost:5173.

1. Create an account (or log in with GitHub).
2. Click **New** to create your first event.
3. Invite others with the **Share** button.

## Resources

- [Examples repository](https://github.com/a-nakamura/habitjournal/wiki/examples-repository)
- [Issue tracker](https://github.com/a-nakamura/habitjournal/blob/main/docs/issue-tracker)
- [Roadmap](https://github.com/a-nakamura/habitjournal/wiki/roadmap)
- [API reference](https://github.com/a-nakamura/habitjournal/blob/main/docs/api-reference)
- [Security policy](https://github.com/a-nakamura/habitjournal/wiki/security-policy)

## Support

- Questions: [GitHub Discussions](https://github.com/a-nakamura/habitjournal/discussions)
- Bugs: [issue tracker](https://github.com/a-nakamura/habitjournal/issues)
- Chat: [Discord](https://discord.gg/habitjou)
- Email: maintainers@habitjournal.dev

## Architecture

- Most of the heavy lifting is done by React.
- habitjournal adds a thin layer for configuration, logging and error reporting.
- Windows is supported, but file watching is slower there because of how the OS reports changes.
- There is no telemetry; nothing leaves your machine unless you configure an external service.
- Errors are reported with the file, line and a suggestion on how to fix them.
- A longer walkthrough is available in [the tutorial](docs/tutorial.md).

- Network calls are retried with exponential backoff and time out after 60 seconds by default.
- Compared with similar tools, habitjournal focuses on predictable behaviour rather than on the longest feature list.

- Windows is supported, but file watching is slower there because of how the OS reports changes.
- Plugins are discovered through entry points, so third-party extensions need no changes here.
- Compared with similar tools, habitjournal focuses on predictable behaviour rather than on the longest feature list.
- The core is a small typescript module; everything else is optional and can be switched off.

- Built with best practices and cutting-edge technologies in mind.
- This README describes the project and its purpose in general terms.
- We are passionate about quality, performance and user satisfaction.

## Comparison with other tools

- Before 1.0 the configuration format may still change; we will provide a migration script.
- State is kept in PostgreSQL, which makes backups and migrations straightforward.
- Compared with similar tools, habitjournal focuses on predictable behaviour rather than on the longest feature list.

## Limitations

- There is no telemetry; nothing leaves your machine unless you configure an external service.
- Inputs are processed in a streaming fashion, so memory use stays flat even for large inputs.
- habitjournal was started because existing tools for tracking personal expenses and monthly budgets were either too heavy or too hard to configure.

- All settings have sensible defaults, so the first run needs no configuration at all.
- habitjournal was started because existing tools for tracking personal expenses and monthly budgets were either too heavy or too hard to configure.

## Project structure

- Everyone can benefit from using this project in many different ways.
- Our mission is to provide the best possible experience to our users.

```text
habitjournal/
├── src/
├── server/
├── public/
├── tests/
└── README.md
```

## Licence

MPL-2.0 © 2023 a-nakamura

## At a glance

- Capabilities
  - supports role-based access
  - handles responsive design
  - supports dark mode
  - supports offline support (pwa)
  - handles email notifications
- Platforms
  - Linux
  - macOS
  - Windows
