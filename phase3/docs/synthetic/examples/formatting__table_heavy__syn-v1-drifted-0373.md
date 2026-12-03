<!-- SYNTHETIC EXAMPLE: syn-v1-drifted-0373 | scenario=drifted | drift_type=formatting | variant=table_heavy | project=web_app | label=good (simulated score 75.0) -->

# Taskplanner

![License](https://img.shields.io/badge/license-MPL--2.0-blue) ![Downloads](https://img.shields.io/pypi/dm/taskplanner) [![Coverage](https://img.shields.io/codecov/c/github/f-ibrahim/taskplanner)](https://codecov.io/gh/f-ibrahim/taskplanner) ![Version](https://img.shields.io/badge/version-0.6.4-green)

👋 Welcome! Taskplanner helps community organisers with organising events with RSVPs and reminders.

It is built with Django, HTMX, PostgreSQL. Feedback and issues are very welcome.

![screenshot](docs/screenshot.png)

## Key Features

- Role-based access
- Offline support (PWA)
- Real-time updates with WebSockets
- OAuth login (GitHub, Google)

## Installing

```bash
git clone https://github.com/f-ibrahim/taskplanner.git
cd taskplanner
uv venv && source .venv/bin/activate
pip install -e .
```

## Basic usage

After starting the server, open http://localhost:8000.

1. Create an account (or log in with GitHub).
2. Click **New** to create your first event.
3. Invite others with the **Share** button.

## Contact

- Questions: [GitHub Discussions](https://github.com/f-ibrahim/taskplanner/discussions)
- Bugs: [issue tracker](https://github.com/f-ibrahim/taskplanner/issues)
- Chat: [Discord](https://discord.gg/taskplan)
- Email: maintainers@taskplanner.dev

## Changelog

- **1.5.0**: reworked logging
- **0.4.0**: improved docs
- **0.3.0**: added error messages
- **1.2.0**: reworked Windows support
- **0.1.0**: fixed performance

Full history: [CHANGELOG.md](https://github.com/f-ibrahim/taskplanner/blob/main/CHANGELOG.md)

## What you get

- **Dark mode**: The project follows semantic versioning; breaking changes are listed in the changelog.
- **Email notifications**: We measured the main operations on a laptop (Apple M2, 16 GB); typical runs finish in 12 ms.
- **OAuth login (GitHub, Google)**: The project follows semantic versioning; breaking changes are listed in the changelog.
- **CSV export**: Benchmarks and the scripts that produce them live in [`benchmarks/`](benchmarks/).
- **Offline support (PWA)**: State is kept in Redis, which makes backups and migrations straightforward.
- **Drag and drop**: The project follows semantic versioning; breaking changes are listed in the changelog.

## Comparison with other tools

Inputs are processed in a streaming fashion, so memory use stays flat even for large inputs. A longer walkthrough is available in [the tutorial](docs/tutorial.md). Large inputs are split into batches of 64 items, which keeps latency low under load.

## Gallery

![demo](docs/images/demo.jpg)

![mobile](docs/images/mobile.jpg)

![settings](docs/images/settings.jpg)

![editor](docs/images/editor.gif)

### Example: with Docker

There is no telemetry; nothing leaves your machine unless you configure an external service.

After starting the server, open http://localhost:8000.

1. Create an account (or log in with GitHub).
2. Click **New** to create your first budget.
3. Invite others with the **Share** button.

## How it works

Benchmarks and the scripts that produce them live in [`benchmarks/`](benchmarks/). Configuration is validated at start-up, and invalid values stop the program with a clear message. All settings have sensible defaults, so the first run needs no configuration at all. Large inputs are split into batches of 100 items, which keeps latency low under load. If you only need the command line, the optional dependencies can be skipped.

## Settings

The possibilities are endless and the future is bright. The project is constantly evolving and improving every day.

Settings are read from environment variables (or a `.env` file):

| Variable | | Default |
|---|---|---|
| `GITHUB_CLIENT_ID` | optional | `./cache` |
| `SESSION_SECRET` | required | `./cache` |
| `SMTP_HOST` | optional | - |
| `DATABASE_URL` | optional | `4` |

## Reference

| Method and path | Description |
|---|---|
| `GET /health` | Liveness check |
| `DELETE /v1/items/{id}` | Delete a resource |
| `POST /v1/items` | Fetch one resource |

## Production

```bash
kubectl apply -f k8s/
```

## 🤝 Contributing

See [CONTRIBUTING.md](https://github.com/f-ibrahim/taskplanner/blob/main/CONTRIBUTING.md). Please run the tests before opening a PR.

## 📄 License

MPL-2.0 © 2024 f-ibrahim

## Credits

Thanks to the Django maintainers.

Questions? Open an issue at https://github.com/f-ibrahim/taskplanner/issues.

## Feature matrix

| Feature | Status | Since |
|---|---|---|
| Responsive design | 🚧 | v2.0 |
| Dark mode | ✅ | planned |
| Real-time updates with WebSockets | ✅ | v2.0 |
| Email notifications | ✅ | planned |
| OAuth login (GitHub, Google) | ❌ | v1.2 |
| Drag and drop | 🚧 | v1.0 |
| CSV export | ❌ | planned |
| Role-based access | ❌ | v1.0 |
| Offline support (PWA) | 🚧 | v2.0 |

## Compatibility

| Platform | Supported |
|---|---|
| Linux | ✅ |
| macOS | ✅ |
| Windows | ✅ |
| Docker | ✅ |
