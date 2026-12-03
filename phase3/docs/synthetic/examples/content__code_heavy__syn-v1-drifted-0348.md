<!-- SYNTHETIC EXAMPLE: syn-v1-drifted-0348 | scenario=drifted | drift_type=content | variant=code_heavy | project=blockchain | label=good (simulated score 71.0) -->

# StakecontractsX

[![CI](https://github.com/datacraft/stakecontracts-x/actions/workflows/ci.yml/badge.svg)](https://github.com/datacraft/stakecontracts-x/actions)

Blockchain project for escrow smart contracts for freelance payments.

Under the hood it uses Hardhat, OpenZeppelin, ethers.js. Feedback and issues are very welcome.

## Setup

Requires Node.js 20+.

```bash
git clone https://github.com/datacraft/stakecontracts-x.git
cd stakecontracts-x
npm install
npx hardhat compile
```

## Examples

Usage is straightforward.

### Example: error handling

Inputs are processed in a streaming fashion, so memory use stays flat even for large inputs.

```bash
npx hardhat test
npx hardhat run scripts/deploy.ts --network sepolia
```

## What you get

- **Event indexing**: StakecontractsX was started because existing tools for escrow smart contracts for freelance payments were either too heavy or too hard to configure.
- **Hardhat test suite**: Configuration is validated at start-up, and invalid values stop the program with a clear message.
- **Upgradeable proxy pattern**: Inputs are processed in a streaming fashion, so memory use stays flat even for large inputs.
- **Deployed on Sepolia**: State is kept in plain JSON files, which makes backups and migrations straightforward.
- **Multi-sig admin**: We measured the main operations on a laptop (Apple M2, 16 GB); typical runs finish in 40 ms.
- **Audited contracts**: Errors are reported with the file, line and a suggestion on how to fix them.

## Performance

Before 1.0 the configuration format may still change; we will provide a migration script. See [the architecture notes](docs/architecture.md) for a diagram of the components. Most of the heavy lifting is done by Hardhat. StakecontractsX adds a thin layer for configuration, logging and error reporting. Inputs are processed in a streaming fashion, so memory use stays flat even for large inputs. Benchmarks and the scripts that produce them live in [`benchmarks/`](benchmarks/).

### Example: with Docker

Compared with similar tools, StakecontractsX focuses on predictable behaviour rather than on the longest feature list.

```bash
npx hardhat test
npx hardhat run scripts/deploy.ts --network sepolia
```

## Screenshots

![architecture](docs/images/architecture.png)

![report](docs/images/report.gif)

![overview](docs/images/overview.jpg)

![demo](docs/images/demo.jpg)

![settings](docs/images/settings.png)

## API Reference

Main entry points:

- `StakecontractsX`: the main class
- `parse()`: runs the operation
- `configure()`: sets global options

Documentation: https://github.com/datacraft/stakecontracts-x#readme · Issues: https://github.com/datacraft/stakecontracts-x/issues

## More examples

```bash
npx hardhat test
npx hardhat run scripts/deploy.ts --network sepolia
```

```bash
npx hardhat test
npx hardhat run scripts/deploy.ts --network sepolia
```

```bash
npx hardhat test
npx hardhat run scripts/deploy.ts --network sepolia
```

```bash
npx hardhat test
npx hardhat run scripts/deploy.ts --network sepolia
```

```bash
npx hardhat test
npx hardhat run scripts/deploy.ts --network sepolia
```

```bash
npx hardhat test
npx hardhat run scripts/deploy.ts --network sepolia
```

```bash
npx hardhat test
npx hardhat run scripts/deploy.ts --network sepolia
```

```bash
npx hardhat test
npx hardhat run scripts/deploy.ts --network sepolia
```

```bash
npx hardhat test
npx hardhat run scripts/deploy.ts --network sepolia
```
