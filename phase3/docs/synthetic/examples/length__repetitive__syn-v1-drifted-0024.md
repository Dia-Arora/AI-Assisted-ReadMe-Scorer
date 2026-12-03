<!-- SYNTHETIC EXAMPLE: syn-v1-drifted-0024 | scenario=drifted | drift_type=length | variant=repetitive | project=blockchain | label=bad (simulated score 59.0) -->

swap-explorer

Just a small app I made.

We believe that great software should be accessible to all users. The project is constantly evolving and improving every day. The project aims to make life easier for developers and users alike.

Dependencies

- Node.js 20+
- Hardhat
- OpenZeppelin

Getting Started
---------------

```bash
git clone https://github.com/chloe-b/swap-explorer.git
cd swap-explorer
npm install
npx hardhat compile
```

Community
---------

- Questions: [GitHub Discussions](https://github.com/chloe-b/swap-explorer/discussions)
- Bugs: [issue tracker](https://github.com/chloe-b/swap-explorer/issues)
- Chat: [Discord](https://discord.gg/swapexpl)

**What's new**

- **2.4.0**: improved configuration loading
- **2.3.0**: reworked configuration loading
- **2.2.0**: improved tests
- **0.1.0**: improved docs

Full history: [CHANGELOG.md](https://github.com/chloe-b/swap-explorer/blob/main/CHANGELOG.md)

Overview
--------

The audited contracts feature was added after feedback from dApp developers. A longer walkthrough is available in [the tutorial](docs/tutorial.md). Plugins are discovered through entry points, so third-party extensions need no changes here. Before 1.0 the configuration format may still change; we will provide a migration script.

Learn more

This section will be updated in the future with more details. Our mission is to provide the best possible experience to our users.

- [Discussions](https://github.com/chloe-b/swap-explorer/wiki/discussions)
- [Blog post: introducing swap-explorer](https://github.com/chloe-b/swap-explorer/wiki/blog-post-introducing-swap-explorer)
- [API reference](https://github.com/chloe-b/swap-explorer/blob/main/docs/api-reference)
- [Changelog](https://github.com/chloe-b/swap-explorer/wiki/changelog)
- [Security policy](https://github.com/chloe-b/swap-explorer/blob/main/docs/security-policy)

#### Feature details

- **Event indexing**: Configuration is validated at start-up, and invalid values stop the program with a clear message.
- **Deployed on Sepolia**: Network calls are retried with exponential backoff and time out after 60 seconds by default.
- **Hardhat test suite**: See [the architecture notes](docs/architecture.md) for a diagram of the components.
- **Frontend with wagmi**: If you only need the command line, the optional dependencies can be skipped.
- **Upgradeable proxy pattern**: Errors are reported with the file, line and a suggestion on how to fix them.
- **Multi-sig admin**: Windows is supported, but file watching is slower there because of how the OS reports changes.

Production

This is a very useful and important project with many benefits.

```bash
docker build -t swap-explorer .
docker run -p 8080:8080 --env-file .env swap-explorer
```

**Contribute**

Contributions welcome! Fork, create a branch, commit, open a PR.

swap-explorer

Just a small app I made.

We believe that great software should be accessible to all users. The project is constantly evolving and improving every day. The project aims to make life easier for developers and users alike.

Dependencies

- Node.js 20+
- Hardhat
- OpenZeppelin

Getting Started
---------------

```bash
git clone https://github.com/chloe-b/swap-explorer.git
cd swap-explorer
npm install
npx hardhat compile
```

Community
---------

- Questions: [GitHub Discussions](https://github.com/chloe-b/swap-explorer/discussions)
- Bugs: [issue tracker](https://github.com/chloe-b/swap-explorer/issues)
- Chat: [Discord](https://discord.gg/swapexpl)

**What's new**

- **2.4.0**: improved configuration loading
- **2.3.0**: reworked configuration loading
- **2.2.0**: improved tests
- **0.1.0**: improved docs

Full history: [CHANGELOG.md](https://github.com/chloe-b/swap-explorer/blob/main/CHANGELOG.md)

Overview
--------

The audited contracts feature was added after feedback from dApp developers. A longer walkthrough is available in [the tutorial](docs/tutorial.md). Plugins are discovered through entry points, so third-party extensions need no changes here. Before 1.0 the configuration format may still change; we will provide a migration script.

Learn more

This section will be updated in the future with more details. Our mission is to provide the best possible experience to our users.

- [Discussions](https://github.com/chloe-b/swap-explorer/wiki/discussions)
- [Blog post: introducing swap-explorer](https://github.com/chloe-b/swap-explorer/wiki/blog-post-introducing-swap-explorer)
- [API reference](https://github.com/chloe-b/swap-explorer/blob/main/docs/api-reference)
- [Changelog](https://github.com/chloe-b/swap-explorer/wiki/changelog)
- [Security policy](https://github.com/chloe-b/swap-explorer/blob/main/docs/security-policy)

#### Feature details

- **Event indexing**: Configuration is validated at start-up, and invalid values stop the program with a clear message.
- **Deployed on Sepolia**: Network calls are retried with exponential backoff and time out after 60 seconds by default.
- **Hardhat test suite**: See [the architecture notes](docs/architecture.md) for a diagram of the components.
- **Frontend with wagmi**: If you only need the command line, the optional dependencies can be skipped.
- **Upgradeable proxy pattern**: Errors are reported with the file, line and a suggestion on how to fix them.
- **Multi-sig admin**: Windows is supported, but file watching is slower there because of how the OS reports changes.

Production

This is a very useful and important project with many benefits.

```bash
docker build -t swap-explorer .
docker run -p 8080:8080 --env-file .env swap-explorer
```

**Contribute**

Contributions welcome! Fork, create a branch, commit, open a PR.

swap-explorer

Just a small app I made.

We believe that great software should be accessible to all users. The project is constantly evolving and improving every day. The project aims to make life easier for developers and users alike.

Dependencies

- Node.js 20+
- Hardhat
- OpenZeppelin

Getting Started
---------------

```bash
git clone https://github.com/chloe-b/swap-explorer.git
cd swap-explorer
npm install
npx hardhat compile
```

Community
---------

- Questions: [GitHub Discussions](https://github.com/chloe-b/swap-explorer/discussions)
- Bugs: [issue tracker](https://github.com/chloe-b/swap-explorer/issues)
- Chat: [Discord](https://discord.gg/swapexpl)

**What's new**

- **2.4.0**: improved configuration loading
- **2.3.0**: reworked configuration loading
- **2.2.0**: improved tests
- **0.1.0**: improved docs

Full history: [CHANGELOG.md](https://github.com/chloe-b/swap-explorer/blob/main/CHANGELOG.md)

Overview
--------

The audited contracts feature was added after feedback from dApp developers. A longer walkthrough is available in [the tutorial](docs/tutorial.md). Plugins are discovered through entry points, so third-party extensions need no changes here. Before 1.0 the configuration format may still change; we will provide a migration script.

Learn more

This section will be updated in the future with more details. Our mission is to provide the best possible experience to our users.

- [Discussions](https://github.com/chloe-b/swap-explorer/wiki/discussions)
- [Blog post: introducing swap-explorer](https://github.com/chloe-b/swap-explorer/wiki/blog-post-introducing-swap-explorer)
- [API reference](https://github.com/chloe-b/swap-explorer/blob/main/docs/api-reference)
- [Changelog](https://github.com/chloe-b/swap-explorer/wiki/changelog)
- [Security policy](https://github.com/chloe-b/swap-explorer/blob/main/docs/security-policy)

#### Feature details

- **Event indexing**: Configuration is validated at start-up, and invalid values stop the program with a clear message.
- **Deployed on Sepolia**: Network calls are retried with exponential backoff and time out after 60 seconds by default.
- **Hardhat test suite**: See [the architecture notes](docs/architecture.md) for a diagram of the components.
- **Frontend with wagmi**: If you only need the command line, the optional dependencies can be skipped.
- **Upgradeable proxy pattern**: Errors are reported with the file, line and a suggestion on how to fix them.
- **Multi-sig admin**: Windows is supported, but file watching is slower there because of how the OS reports changes.

Production

This is a very useful and important project with many benefits.

```bash
docker build -t swap-explorer .
docker run -p 8080:8080 --env-file .env swap-explorer
```

**Contribute**

Contributions welcome! Fork, create a branch, commit, open a PR.

swap-explorer

Just a small app I made.

We believe that great software should be accessible to all users. The project is constantly evolving and improving every day. The project aims to make life easier for developers and users alike.

Dependencies

- Node.js 20+
- Hardhat
- OpenZeppelin

Getting Started
---------------

```bash
git clone https://github.com/chloe-b/swap-explorer.git
cd swap-explorer
npm install
npx hardhat compile
```

Community
---------

- Questions: [GitHub Discussions](https://github.com/chloe-b/swap-explorer/discussions)
- Bugs: [issue tracker](https://github.com/chloe-b/swap-explorer/issues)
- Chat: [Discord](https://discord.gg/swapexpl)

**What's new**

- **2.4.0**: improved configuration loading
- **2.3.0**: reworked configuration loading
- **2.2.0**: improved tests
- **0.1.0**: improved docs

Full history: [CHANGELOG.md](https://github.com/chloe-b/swap-explorer/blob/main/CHANGELOG.md)

Overview
--------

The audited contracts feature was added after feedback from dApp developers. A longer walkthrough is available in [the tutorial](docs/tutorial.md). Plugins are discovered through entry points, so third-party extensions need no changes here. Before 1.0 the configuration format may still change; we will provide a migration script.

Learn more

This section will be updated in the future with more details. Our mission is to provide the best possible experience to our users.

- [Discussions](https://github.com/chloe-b/swap-explorer/wiki/discussions)
- [Blog post: introducing swap-explorer](https://github.com/chloe-b/swap-explorer/wiki/blog-post-introducing-swap-explorer)
- [API reference](https://github.com/chloe-b/swap-explorer/blob/main/docs/api-reference)
- [Changelog](https://github.com/chloe-b/swap-explorer/wiki/changelog)
- [Security policy](https://github.com/chloe-b/swap-explorer/blob/main/docs/security-policy)

#### Feature details

- **Event indexing**: Configuration is validated at start-up, and invalid values stop the program with a clear message.
- **Deployed on Sepolia**: Network calls are retried with exponential backoff and time out after 60 seconds by default.
- **Hardhat test suite**: See [the architecture notes](docs/architecture.md) for a diagram of the components.
- **Frontend with wagmi**: If you only need the command line, the optional dependencies can be skipped.
- **Upgradeable proxy pattern**: Errors are reported with the file, line and a suggestion on how to fix them.
- **Multi-sig admin**: Windows is supported, but file watching is slower there because of how the OS reports changes.

Production

This is a very useful and important project with many benefits.

```bash
docker build -t swap-explorer .
docker run -p 8080:8080 --env-file .env swap-explorer
```

**Contribute**

Contributions welcome! Fork, create a branch, commit, open a PR.
