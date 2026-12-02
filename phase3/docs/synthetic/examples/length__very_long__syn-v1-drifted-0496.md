<!-- SYNTHETIC EXAMPLE: syn-v1-drifted-0496 | scenario=drifted | drift_type=length | variant=very_long | project=data_science | label=bad (simulated score 60.0) -->

# salary-dashboard-x

👋 Welcome! salary-dashboard-x helps students with exploring house prices and their main drivers.

Under the hood it uses tidyverse, ggplot2, R Markdown. The goal is to keep it small and easy to read.

What it does:

- Cleaned dataset included
- Clear conclusions section
- Interactive Plotly charts
- Statistical tests

Dependencies:

- R 4.3+
- tidyverse
- ggplot2

Installation:

Requires R 4.3+.

```r
install.packages("renv")
renv::restore()
```

**How to use**

```bash
Rscript -e 'rmarkdown::render("analysis.Rmd")'
```

The report is written to `analysis.html`.

ENDPOINTS

Main entry points:

- `SalaryDashboardX`: the main class
- `export()`: runs the operation
- `configure()`: sets global options

ENVIRONMENT VARIABLES

Settings are read from environment variables (or a `.env` file):

| Variable | | Default |
|---|---|---|
| `CACHE_DIR` | required | `./cache` |
| `TIMEOUT_SECONDS` | required | - |
| `MAX_WORKERS` | optional | `info` |

Dataset:

The data comes from a public Kaggle dataset (link in `data/README.md`). Download it to `data/raw/` before running.

PRODUCTION

```bash
docker build -t salary-dashboard-x .
docker run -p 8080:8080 --env-file .env salary-dashboard-x
```

FAQ

**It fails with a permission error.** Run it from a folder you own, or set `CACHE_DIR`.

**Does it work on Windows?** Not yet, see issue #12.

Project structure:

```text
salary-dashboard-x/
├── src/
├── tests/
├── docs/
└── README.md
```

Findings:

| Model | Accuracy |
|---|---|
| Baseline | 0.831 |
| Ours | 0.95 |

See `reports/` for the full evaluation.

RUNNING TESTS

```bash
Rscript -e 'testthat::test_dir("tests")'
```

CI runs the same command on every pull request.

**Concepts**

Most of the heavy lifting is done by tidyverse. salary-dashboard-x adds a thin layer for configuration, logging and error reporting. Each component can be tested in isolation; the test suite runs in about 30 seconds.

Inputs are processed in a streaming fashion, so memory use stays flat even for large inputs. All settings have sensible defaults, so the first run needs no configuration at all. Known limitation: very large inputs (over 4 GB) are not supported yet. The cleaned dataset included feature was added after feedback from students.

Before 1.0 the configuration format may still change; we will provide a migration script. Inputs are processed in a streaming fashion, so memory use stays flat even for large inputs. We measured the main operations on a laptop (Apple M2, 16 GB); typical runs finish in 85 ms. The project follows semantic versioning; breaking changes are listed in the changelog. There is no telemetry; nothing leaves your machine unless you configure an external service.

Example: with Docker

All settings have sensible defaults, so the first run needs no configuration at all.

```bash
Rscript -e 'rmarkdown::render("analysis.Rmd")'
```

The report is written to `analysis.html`.

LINKS

- [Issue tracker](https://github.com/kpatel/salary-dashboard-x/blob/main/docs/issue-tracker)
- [Blog post: introducing salary-dashboard-x](https://github.com/kpatel/salary-dashboard-x/blob/main/docs/blog-post-introducing-salary-dashboard-x)
- [Changelog](https://github.com/kpatel/salary-dashboard-x/blob/main/docs/changelog)
- [API reference](https://github.com/kpatel/salary-dashboard-x/blob/main/docs/api-reference)
- [Code of conduct](https://github.com/kpatel/salary-dashboard-x/blob/main/docs/code-of-conduct)
- [Discussions](https://github.com/kpatel/salary-dashboard-x/wiki/discussions)
- [Roadmap](https://github.com/kpatel/salary-dashboard-x/wiki/roadmap)
- [Conference talk (video)](https://github.com/kpatel/salary-dashboard-x/blob/main/docs/conference-talk-video)
- [Migration guide](https://github.com/kpatel/salary-dashboard-x/blob/main/docs/migration-guide)

**What's new**

- **0.5.0**: reworked configuration loading
- **2.4.0**: improved the CLI
- **1.3.0**: reworked docs
- **2.2.0**: added error messages
- **0.1.0**: added error messages

Full history: [CHANGELOG.md](https://github.com/kpatel/salary-dashboard-x/blob/main/CHANGELOG.md)

Example: batch processing

Most of the heavy lifting is done by tidyverse. salary-dashboard-x adds a thin layer for configuration, logging and error reporting.

```bash
Rscript -e 'rmarkdown::render("analysis.Rmd")'
```

The report is written to `analysis.html`.

Example: error handling

Configuration is validated at start-up, and invalid values stop the program with a clear message.

```bash
Rscript -e 'rmarkdown::render("analysis.Rmd")'
```

The report is written to `analysis.html`.

Roadmap:

- [x] Windows support
- [ ] Mobile layout
- [ ] i18n

Credits:

Icons by [Lucide](https://lucide.dev).

🤝 CONTRIBUTING

See [CONTRIBUTING.md](https://github.com/kpatel/salary-dashboard-x/blob/main/CONTRIBUTING.md). Please run the tests before opening a PR.

**📄 License**

This project is licensed under the MIT License - see [LICENSE](LICENSE).

Full docs: https://salary-dashboard-x.readthedocs.io

## Changelog

### v3.23.2
- Removed Windows paths
- Updated dependencies
### v0.22.1
- Improved retry logic
- Faster start-up
### v1.21.9
- Improved logging
- Faster start-up
### v3.20.7
- Improved type hints
- Updated dependencies
### v3.19.1
- Fixed docs
- Better error messages
### v0.18.7
- Removed logging
- New option `--quiet`
### v1.17.4
- Fixed logging
- Updated dependencies
### v1.16.3
- Removed memory usage
- Faster start-up
### v3.15.0
- Added memory usage
- Updated dependencies
### v3.14.7
- Fixed Windows paths
- Better error messages
### v1.13.4
- Improved parsing of edge cases
- Updated dependencies
### v3.12.8
- Removed the CLI help
- Updated dependencies
### v2.11.4
- Removed the CLI help
- New option `--quiet`
### v0.10.9
- Improved retry logic
- Better error messages
### v1.9.1
- Fixed the CLI help
- New option `--quiet`
### v1.8.0
- Improved retry logic
- Better error messages
### v0.7.7
- Added retry logic
- Updated dependencies
### v2.6.2
- Improved Windows paths
- New option `--quiet`
### v0.5.1
- Fixed logging
- Better error messages
### v1.4.8
- Improved logging
- Faster start-up
### v1.3.5
- Added retry logic
- New option `--quiet`
### v2.2.6
- Removed memory usage
- Updated dependencies
### v0.1.0
- Improved logging
- Better error messages
