<!-- SYNTHETIC EXAMPLE: syn-v1-drifted-0153 | scenario=drifted | drift_type=structure | variant=no_install | project=dev_tool | label=bad (simulated score 30.0) -->

logdoctor

This is a cool project made with love.

Screenshots

![dark mode](docs/images/dark-mode.gif)

![editor](docs/images/editor.png)

![demo](docs/images/demo.jpg)

**Comparison with other tools**

The public API is small on purpose: one entry point, a handful of options and clear return types. See [the architecture notes](docs/architecture.md) for a diagram of the components.

Benchmarks and the scripts that produce them live in [`benchmarks/`](benchmarks/). The data model has three main objects: projects, runs and results. Each run belongs to one project. Inputs are processed in a streaming fashion, so memory use stays flat even for large inputs. Logs are structured JSON, so they can be shipped to any log platform without parsing rules. All settings have sensible defaults, so the first run needs no configuration at all.

Documentation

- [Blog post: introducing logdoctor](https://github.com/hanna-s/logdoctor/blob/main/docs/blog-post-introducing-logdoctor)
- [Conference talk (video)](https://github.com/hanna-s/logdoctor/blob/main/docs/conference-talk-video)
- [Discussions](https://github.com/hanna-s/logdoctor/blob/main/docs/discussions)
- [Changelog](https://github.com/hanna-s/logdoctor/wiki/changelog)
- [Examples repository](https://github.com/hanna-s/logdoctor/blob/main/docs/examples-repository)
- [Roadmap](https://github.com/hanna-s/logdoctor/blob/main/docs/roadmap)
- [Migration guide](https://github.com/hanna-s/logdoctor/blob/main/docs/migration-guide)
- [API reference](https://github.com/hanna-s/logdoctor/blob/main/docs/api-reference)
- [Issue tracker](https://github.com/hanna-s/logdoctor/blob/main/docs/issue-tracker)

Comparison with other tools

The core is a small rust module; everything else is optional and can be switched off. Large inputs are split into batches of 1000 items, which keeps latency low under load. Plugins are discovered through entry points, so third-party extensions need no changes here. There is no telemetry; nothing leaves your machine unless you configure an external service.
