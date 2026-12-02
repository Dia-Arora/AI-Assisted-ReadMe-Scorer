<!-- SYNTHETIC EXAMPLE: syn-v1-drifted-0010 | scenario=drifted | drift_type=formatting | variant=html_heavy | project=web_app | label=good (simulated score 62.0) -->

<h1 align="center">
  <img src="docs/logo.svg" width="120"><br>
  recipeplanner-pro
</h1>

<p align="center">
  <a href="https://github.com/ewong/recipeplanner-pro/actions"><img src="https://img.shields.io/badge/build-passing-brightgreen"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0-blue"></a>
</p>


![Downloads](https://img.shields.io/pypi/dm/recipeplanner-pro) [![CI](https://github.com/ewong/recipeplanner-pro/actions/workflows/ci.yml/badge.svg)](https://github.com/ewong/recipeplanner-pro/actions)

recipeplanner-pro is a web application for sharing and scaling family recipes. It is intended for home cooks.

Under the hood it uses React, Vite, Express, PostgreSQL. It started as a weekend project and grew from there.

<details>
<summary><b>📸 Screenshots</b></summary>

![Dark mode](docs/dark_mode.png)
![Settings](docs/settings.png)
![Editor](docs/editor.png)

</details>
<details>
<summary><b>Requirements</b></summary>

- Node.js 20+
- React

</details>
<details>
<summary><b>Contact</b></summary>

- Questions: [GitHub Discussions](https://github.com/ewong/recipeplanner-pro/discussions)
- Bugs: [issue tracker](https://github.com/ewong/recipeplanner-pro/issues)
- Chat: [Discord](https://discord.gg/recipepl)

</details>
<details>
<summary><b>What you get</b></summary>

- **Drag and drop**: See [the architecture notes](docs/architecture.md) for a diagram of the components.
- **Real-time updates with WebSockets**: The core is a small typescript module; everything else is optional and can be switched off.
- **Dark mode**: See [the architecture notes](docs/architecture.md) for a diagram of the components.
- **Responsive design**: Compared with similar tools, recipeplanner-pro focuses on predictable behaviour rather than on the longest feature list.
- **Role-based access**: Before 1.0 the configuration format may still change; we will provide a migration script.
- **OAuth login (GitHub, Google)**: Plugins are discovered through entry points, so third-party extensions need no changes here.
- **Offline support (PWA)**: Configuration is validated at start-up, and invalid values stop the program with a clear message.
- **Email notifications**: There is no telemetry; nothing leaves your machine unless you configure an external service.

The possibilities are endless and the future is bright.

</details>
## Links

- [Design document](https://github.com/ewong/recipeplanner-pro/blob/main/docs/design-document)
- [Changelog](https://github.com/ewong/recipeplanner-pro/blob/main/docs/changelog)
- [Blog post: introducing recipeplanner-pro](https://github.com/ewong/recipeplanner-pro/wiki/blog-post-introducing-recipeplanner-pro)
- [Code of conduct](https://github.com/ewong/recipeplanner-pro/wiki/code-of-conduct)
- [Documentation](https://github.com/ewong/recipeplanner-pro/blob/main/docs/documentation)

<details>
<summary><b>Overview</b></summary>

Windows is supported, but file watching is slower there because of how the OS reports changes. Inputs are processed in a streaming fashion, so memory use stays flat even for large inputs. Most of the heavy lifting is done by React. recipeplanner-pro adds a thin layer for configuration, logging and error reporting. Before 1.0 the configuration format may still change; we will provide a migration script. A longer walkthrough is available in [the tutorial](docs/tutorial.md).

All settings have sensible defaults, so the first run needs no configuration at all. Logs are structured JSON, so they can be shipped to any log platform without parsing rules. Each component can be tested in isolation; the test suite runs in about 60 seconds.

### Example: basic usage

Each component can be tested in isolation; the test suite runs in about 30 seconds.

After starting the server, open http://localhost:5173.

1. Create an account (or log in with GitHub).
2. Click **New** to create your first board.
3. Invite others with the **Share** button.

</details>
## What's new

- **0.5.0**: fixed the CLI
- **1.4.0**: fixed performance
- **1.3.0**: added docs
- **1.2.0**: reworked error messages
- **2.1.0**: improved logging

Full history: [CHANGELOG.md](https://github.com/ewong/recipeplanner-pro/blob/main/CHANGELOG.md)

<details>
<summary><b>Limitations</b></summary>

We measured the main operations on a laptop (Apple M2, 16 GB); typical runs finish in 12 ms. Configuration is validated at start-up, and invalid values stop the program with a clear message. Each component can be tested in isolation; the test suite runs in about 60 seconds.

Logs are structured JSON, so they can be shipped to any log platform without parsing rules. The project follows semantic versioning; breaking changes are listed in the changelog. Benchmarks and the scripts that produce them live in [`benchmarks/`](benchmarks/). The core is a small typescript module; everything else is optional and can be switched off. Configuration is validated at start-up, and invalid values stop the program with a clear message.

The project follows semantic versioning; breaking changes are listed in the changelog. Inputs are processed in a streaming fashion, so memory use stays flat even for large inputs. The public API is small on purpose: one entry point, a handful of options and clear return types. State is kept in a local cache directory, which makes backups and migrations straightforward.

</details>
<details>
<summary><b>Background</b></summary>

We measured the main operations on a laptop (Apple M2, 16 GB); typical runs finish in 40 ms. Windows is supported, but file watching is slower there because of how the OS reports changes. A longer walkthrough is available in [the tutorial](docs/tutorial.md). Most of the heavy lifting is done by React. recipeplanner-pro adds a thin layer for configuration, logging and error reporting.

### Example: in a script

Large inputs are split into batches of 1000 items, which keeps latency low under load.

After starting the server, open http://localhost:5173.

1. Create an account (or log in with GitHub).
2. Click **New** to create your first board.
3. Invite others with the **Share** button.

</details>
<details>
<summary><b>Setup</b></summary>

```bash
git clone https://github.com/ewong/recipeplanner-pro.git
cd recipeplanner-pro
pnpm install
cp .env.example .env
pnpm run dev
```

</details>
<details>
<summary><b>Examples</b></summary>

After starting the server, open http://localhost:5173.

1. Create an account (or log in with GitHub).
2. Click **New** to create your first event.
3. Invite others with the **Share** button.

</details>
## Known issues

**It fails with a permission error.** Run it from a folder you own, or set `CACHE_DIR`.

**Does it work on Windows?** Not yet, see issue #12.

<details>
<summary><b>Repository layout</b></summary>

```text
recipeplanner-pro/
├── src/
├── server/
├── public/
├── tests/
└── README.md
```

</details>
## Deploy

```bash
docker build -t recipeplanner-pro .
docker run -p 8080:8080 --env-file .env recipeplanner-pro
```

<details>
<summary><b>How to contribute</b></summary>

Pull requests are welcome. For major changes, please open an issue first to discuss what you would like to change.

</details>
<details>
<summary><b>📄 License</b></summary>

[GPL-3.0](LICENSE)

Documentation: https://github.com/ewong/recipeplanner-pro#readme · Issues: https://github.com/ewong/recipeplanner-pro/issues

</details>
