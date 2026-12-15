---
title: Architecture decisions
description: "The architecture decision records (ADRs) of Horkos: what each decided, why, and what it costs."
---

# Architecture decisions

An architecture decision record (ADR) is a short document that records one decision about how Horkos is built: the context that forced it, the options weighed, what was chosen, and what follows from it, good and bad. Each one has a number and a status, and lives in `docs/adr/`.

ADRs are kept, never rewritten. A decision that changes gets a new ADR that supersedes the old one, so the record shows what was decided, when and why, even after it stops being true. Each ADR states only facts that hold in the repository or in a source it links.

## When an ADR is needed

[Governance](../community/governance.md#how-decisions-are-made) lists the changes that need one. If you are not sure, ask in the issue or Discussion for the change.

## Propose an ADR

1. Copy [the template](template.md) to `docs/adr/NNNN-short-slug.md`, with the next free number, and fill it in. Set the status to Proposed.
2. Add its row to the table below.
3. Run `just check-adrs`. It says what to fix, if anything.
4. Open a pull request titled `docs(adr): ...`, such as `docs(adr): record the snapshot format for the ledger`, and label it `adr`.

Discussion happens on the pull request. When the maintainer agrees, the author sets the status to Accepted and the date to the day it merges, in the ADR and in its row. The ADR is accepted when the pull request is merged. A proposal that is turned down is closed, not merged, so no ADR on `main` is ever Rejected.

## Supersede an ADR

To change an accepted decision, propose a new ADR. In the same pull request:

1. Add a line to the new ADR's Links section: `Supersedes [ADR-NNNN](NNNN-short-slug.md).`
2. Set the old ADR's status to `Superseded by ADR-NNNN`, naming the new one, in its front matter, in the line under its heading and in its row. Change nothing else in it.

An ADR whose decision no longer applies, with nothing to replace it, is marked Deprecated the same way. `just check-adrs` checks that a superseded ADR names one that exists, and that the new ADR says it supersedes the old.

## Records

| ADR | Title | Status | Date |
| --- | --- | --- | --- |
| [0001](0001-one-monorepo.md) | One monorepo | Accepted | 12 Dec 2026 |
| [0002](0002-jsonl-ledger.md) | An append-only JSONL ledger for room state | Superseded by ADR-0005 | 12 Dec 2026 |
| [0003](0003-yaml-configuration.md) | YAML for product configuration | Accepted | 12 Dec 2026 |
| [0004](0004-zensical-docs-site.md) | Zensical for the docs site | Accepted | 12 Dec 2026 |
| [0005](0005-sqlite-event-store.md) | An SQLite event store for the ledger | Accepted | 12 Dec 2026 |
| [0006](0006-engine-interface.md) | A provider-neutral async engine interface | Accepted | 12 Dec 2026 |
| [0007](0007-room-server-security-model.md) | The room server's security model | Accepted | 12 Dec 2026 |
| [0008](0008-secrets.md) | Secrets | Accepted | 13 Dec 2026 |
| [0009](0009-local-access-token.md) | Local access token | Accepted | 13 Dec 2026 |
| [0010](0010-books-on-the-ledger.md) | Books on the ledger: pure decide and evolve, one service per book | Accepted | 14 Dec 2026 |
| [0011](0011-one-lock-for-a-rooms-books.md) | One lock for the books of a room | Accepted | 14 Dec 2026 |

Design choices, such as the fonts, colours and the GO confirmation, are recorded in the design system's [decision log](../design/decisions.md), not here.
