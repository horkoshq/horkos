# Governance

Horkos is a young project with one maintainer. This document describes how it is run today. It will change as the project grows.

## Current model

Horkos has a single maintainer, Thomas Bernier ([@thomasbernier97](https://github.com/thomasbernier97)). The maintainer makes the final decision on scope, design, releases and who becomes a maintainer.

## Roles

- **Users** run Horkos. They ask questions, report bugs and share ideas.
- **Contributors** improve the project with code, docs, bug reports, reviews or design feedback. Anyone can be a contributor. There is nothing to sign up for.
- **Maintainers** review and merge pull requests, triage issues, publish releases and enforce the [Code of Conduct](CODE_OF_CONDUCT.md). Maintainers are listed in [`.github/CODEOWNERS`](.github/CODEOWNERS).

## How decisions are made

Most decisions are made in public, in issues and [GitHub Discussions](https://github.com/horkoshq/horkos/discussions). Anyone can take part. The maintainer looks for agreement. When there is none, the maintainer decides and explains why.

Architectural decisions are recorded as an ADR (architecture decision record) in [`docs/adr/`](docs/adr/index.md). This covers changes to the Review by Hash protocol, public APIs, configuration and storage formats, the security model, and new major dependencies. An ADR states the context, the options considered, the decision and its consequences, as [the template](docs/adr/template.md) lays out. It is proposed in a pull request titled `docs(adr): ...`, discussed on that pull request, and accepted when it is merged. To change an accepted decision, write a new ADR that supersedes it: the old one is kept and marked as superseded. The [ADR index](docs/adr/index.md) lists every ADR and gives the steps.

Security reports are handled in private, as described in [SECURITY.md](SECURITY.md). Conduct reports are handled as described in the [Code of Conduct](CODE_OF_CONDUCT.md).

## Becoming a maintainer

Maintainers are contributors who have made sustained, quality contributions over time: code, reviews, docs and help for other people, along with respectful conduct. There is no fixed threshold. When a contributor has shown that over time, the existing maintainers may invite them to become a maintainer. A new maintainer is added to `.github/CODEOWNERS` by pull request.

A maintainer can step down at any time by saying so.

## Changing this document

This document changes by pull request, like any other file. A change to how decisions are made stays open for comment for at least seven days before it is merged.

## If the maintainer steps away

Horkos depends on one person for now. If the maintainer steps away, they will aim to say so in a pinned Discussion and either hand the project to a willing contributor or mark the repository as unmaintained. If there is no maintainer activity for six months and no notice, treat the project as unmaintained.

Horkos is licensed under the Apache License 2.0, so anyone may fork it and carry on the work under that licence.
