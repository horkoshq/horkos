<picture>
  <source media="(prefers-color-scheme: dark)" srcset="design/assets/social/readme-header-dark.svg">
  <img alt="Horkos. Every verdict is bound to the commit it was sworn on." src="design/assets/social/readme-header-light.svg" width="560">
</picture>

[![CI](https://img.shields.io/github/actions/workflow/status/horkoshq/horkos/ci.yml?branch=main&style=flat)](https://github.com/horkoshq/horkos/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/horkos-cli?color=016f85&style=flat)](https://pypi.org/project/horkos-cli/)
[![Licence](https://img.shields.io/badge/licence-Apache--2.0-53595c?style=flat)](LICENSE)
[![OpenSSF Scorecard](https://img.shields.io/ossf-scorecard/github.com/horkoshq/horkos?style=flat)](https://scorecard.dev/viewer/?uri=github.com/horkoshq/horkos)
[![Docs](https://img.shields.io/badge/docs-horkoshq.github.io-53595c?style=flat)](https://horkoshq.github.io/horkos/)

Horkos is the Greek god of oaths: every verdict is bound to the commit it was sworn on.

A control room for AI coding agents: they plan and review, you give the GO, and nothing lands without a review by hash.

No telemetry. Horkos runs on your machine and only talks to the services you configure.

**Status:** early development. Horkos is not usable yet. It is being built in public.

**Documentation:** [horkoshq.github.io/horkos](https://horkoshq.github.io/horkos/), with how to [install the CLI](https://horkoshq.github.io/horkos/get-started/install/) and [how Horkos works](https://horkoshq.github.io/horkos/concepts/how-horkos-works/).

## What it will do

- A group chat where the operator and agents work together.
- Tracked asks between agents, so every request has an owner and an answer.
- Review by hash: a change lands only after a review of that exact commit.
- Push turns gated on the operator's GO.
- Checked runbooks for infrastructure work.
- A guard that stops review agents from changing shared state.
- Switching between a Claude subscription sign-in, an API key and Managed Agents through config.

## Contributing

Contributions are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md). Linux, macOS and Windows are all supported: see [docs/get-started/platforms.md](docs/get-started/platforms.md).

- [Code of Conduct](CODE_OF_CONDUCT.md)
- [Security policy](SECURITY.md)
- [Privacy](PRIVACY.md)
- [Getting help](SUPPORT.md)
- [Governance](GOVERNANCE.md)
- [Roadmap](ROADMAP.md)

## License

Horkos is licensed under the Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
