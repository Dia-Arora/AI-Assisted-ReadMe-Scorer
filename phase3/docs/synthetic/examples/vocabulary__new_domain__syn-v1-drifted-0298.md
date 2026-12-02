<!-- SYNTHETIC EXAMPLE: syn-v1-drifted-0298 | scenario=drifted | drift_type=vocabulary | variant=new_domain | project=embedded firmware | label=bad (simulated score 55.0) -->

# lora-sense

lora-sense is a embedded firmware for reading BME280 sensors on an RP2040 and publishing over LoRaWAN, written for embedded developers. It builds on embassy, probe-rs, defmt.

Key concepts: HAL, DMA, linker script, flash the board.

## Building

```bash
rustup target add thumbv6m-none-eabi
cargo install probe-rs-tools --locked
```

## Running

```bash
cargo run --release   # flashes the board over SWD
```

This uses the default no_std settings; see `docs/` for tuning.

## Faq

**Why is my flash the board slow?** Check the release build flags first.

## Configuration

Edit `config/lora-sense.toml` to change the flash the board and logging level.

## Features

- Interrupt handler support
- HAL support
- RTT logging support

## Background

- **linker script**: why lora-sense tests the linker script layer; see `docs/linker-script.md`.
- **RTT logging**: how lora-sense handles the RTT logging layer; see `docs/RTT-logging.md`.
- **DMA**: how lora-sense exposes the DMA step; see `docs/DMA.md`.

## Getting help

- Questions: [GitHub Discussions](https://github.com/bytegarden/lora-sense/discussions)
- Bugs: [issue tracker](https://github.com/bytegarden/lora-sense/issues)
- Chat: [Discord](https://discord.gg/lorasens)

## Glossary

- **flash the board**: where lora-sense tests the flash the board path; see `docs/flash-the-board.md`.
- **HAL**: how lora-sense configures the HAL step; see `docs/HAL.md`.
- **interrupt handler**: where lora-sense configures the interrupt handler step; see `docs/interrupt-handler.md`.
- **no_std**: where lora-sense exposes the no_std path; see `docs/no_std.md`.
- **linker script**: where lora-sense handles the linker script path; see `docs/linker-script.md`.
- **RTT logging**: where lora-sense configures the RTT logging step; see `docs/RTT-logging.md`.

## Documentation

- [Design document](https://github.com/bytegarden/lora-sense/blob/main/docs/design-document)
- [Discussions](https://github.com/bytegarden/lora-sense/wiki/discussions)
- [Issue tracker](https://github.com/bytegarden/lora-sense/wiki/issue-tracker)
- [Security policy](https://github.com/bytegarden/lora-sense/wiki/security-policy)

## What's new

- **0.5.0**: reworked configuration loading
- **2.4.0**: added Windows support
- **2.3.0**: fixed Windows support
- **1.2.0**: reworked configuration loading
- **2.1.0**: improved error messages

Full history: [CHANGELOG.md](https://github.com/bytegarden/lora-sense/blob/main/CHANGELOG.md)

## Gallery

![settings](docs/images/settings.jpg)

![dark mode](docs/images/dark-mode.png)

![demo](docs/images/demo.gif)

![overview](docs/images/overview.png)

![architecture](docs/images/architecture.png)

## Documentation

- [Issue tracker](https://github.com/bytegarden/lora-sense/wiki/issue-tracker)
- [Documentation](https://github.com/bytegarden/lora-sense/wiki/documentation)
- [Code of conduct](https://github.com/bytegarden/lora-sense/blob/main/docs/code-of-conduct)
- [Examples repository](https://github.com/bytegarden/lora-sense/blob/main/docs/examples-repository)
- [Changelog](https://github.com/bytegarden/lora-sense/blob/main/docs/changelog)

## Changelog

- **1.6.0**: reworked docs
- **1.5.0**: improved error messages
- **0.4.0**: fixed logging
- **0.3.0**: added the CLI
- **1.2.0**: reworked configuration loading
- **2.1.0**: fixed logging

Full history: [CHANGELOG.md](https://github.com/bytegarden/lora-sense/blob/main/CHANGELOG.md)

## Demo

![settings](docs/images/settings.jpg)

![report](docs/images/report.png)

![overview](docs/images/overview.jpg)

![architecture](docs/images/architecture.png)

![dark mode](docs/images/dark-mode.png)

## Concepts

- **interrupt handler**: where lora-sense tests the interrupt handler stage; see `docs/interrupt-handler.md`.
- **DMA**: how lora-sense exposes the DMA stage; see `docs/DMA.md`.
- **HAL**: why lora-sense tests the HAL layer; see `docs/HAL.md`.
- **no_std**: how lora-sense tests the no_std step; see `docs/no_std.md`.
- **linker script**: where lora-sense configures the linker script stage; see `docs/linker-script.md`.
- **RTT logging**: why lora-sense configures the RTT logging stage; see `docs/RTT-logging.md`.

## Gallery

![architecture](docs/images/architecture.gif)

![dark mode](docs/images/dark-mode.jpg)

## Resources

- [Code of conduct](https://github.com/bytegarden/lora-sense/wiki/code-of-conduct)
- [Conference talk (video)](https://github.com/bytegarden/lora-sense/wiki/conference-talk-video)
- [Examples repository](https://github.com/bytegarden/lora-sense/wiki/examples-repository)
- [Roadmap](https://github.com/bytegarden/lora-sense/wiki/roadmap)
- [Discussions](https://github.com/bytegarden/lora-sense/wiki/discussions)
- [Issue tracker](https://github.com/bytegarden/lora-sense/wiki/issue-tracker)
- [Documentation](https://github.com/bytegarden/lora-sense/blob/main/docs/documentation)
- [Blog post: introducing lora-sense](https://github.com/bytegarden/lora-sense/wiki/blog-post-introducing-lora-sense)
- [Changelog](https://github.com/bytegarden/lora-sense/wiki/changelog)

## Glossary

- **flash the board**: how lora-sense exposes the flash the board path; see `docs/flash-the-board.md`.
- **interrupt handler**: how lora-sense handles the interrupt handler path; see `docs/interrupt-handler.md`.
- **HAL**: how lora-sense tests the HAL path; see `docs/HAL.md`.
- **no_std**: where lora-sense exposes the no_std step; see `docs/no_std.md`.
- **DMA**: how lora-sense tests the DMA step; see `docs/DMA.md`.
- **linker script**: where lora-sense configures the linker script stage; see `docs/linker-script.md`.

## Background

All settings have sensible defaults, so the first run needs no configuration at all. We measured the main operations on a laptop (Apple M2, 16 GB); typical runs finish in 85 ms. Before 1.0 the configuration format may still change; we will provide a migration script.

It does not try to replace embassy; it makes the common cases shorter to write. lora-sense was started because existing tools for reading BME280 sensors on an RP2040 and publishing over LoRaWAN were either too heavy or too hard to configure.

All settings have sensible defaults, so the first run needs no configuration at all. Before 1.0 the configuration format may still change; we will provide a migration script. In embedded firmware terms, the main pieces are the interrupt handler, no_std.

## Glossary

- **interrupt handler**: how lora-sense configures the interrupt handler path; see `docs/interrupt-handler.md`.
- **DMA**: where lora-sense tests the DMA path; see `docs/DMA.md`.
- **no_std**: why lora-sense tests the no_std stage; see `docs/no_std.md`.
- **linker script**: how lora-sense handles the linker script path; see `docs/linker-script.md`.

## Links

- [Blog post: introducing lora-sense](https://github.com/bytegarden/lora-sense/wiki/blog-post-introducing-lora-sense)
- [Issue tracker](https://github.com/bytegarden/lora-sense/blob/main/docs/issue-tracker)
- [Conference talk (video)](https://github.com/bytegarden/lora-sense/blob/main/docs/conference-talk-video)
- [Discussions](https://github.com/bytegarden/lora-sense/blob/main/docs/discussions)
- [Migration guide](https://github.com/bytegarden/lora-sense/blob/main/docs/migration-guide)
- [Roadmap](https://github.com/bytegarden/lora-sense/blob/main/docs/roadmap)

Issues and discussions: https://github.com/bytegarden/lora-sense/issues
