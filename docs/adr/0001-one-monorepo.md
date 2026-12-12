---
title: "ADR-0001: One monorepo"
description: "The server, web UI, desktop app, docs and governance files live in one repository, with just as the single entry point."
status: Accepted
date: 2026-12-12
decided: 2026-12-11
---

# ADR-0001: One monorepo

**Status:** Accepted. **Date:** 12 Dec 2026. **Decided:** 11 Dec 2026.

## Context and problem

Horkos has several parts: a Python server and CLI in `server/`, a React web UI in `web/`, a Tauri desktop app in `desktop/`, the docs site in `docs/`, the design system in `design/`, and the governance and repository tooling files at the root. Examples will join them.

These parts change together. The Review by Hash protocol, the server that implements it and the UI that shows its states move in step: a new state is a change to the design vocabulary, the server and the web UI at once. The question is whether they live in one repository or in one repository each.

## Decision drivers

- A change that spans parts must land, and be reviewed, as one change.
- Contributors need one place to start and one way to run every check.
- The required checks on `main` must cover every part.
- Each toolchain's versions must stay pinned and reproducible.

## Options considered

### One monorepo, with just as the single entry point

- Good: a change to the protocol, the server and the UI is one pull request and one commit on `main`.
- Good: one `justfile` runs every task for every part, the same way locally and in CI.
- Good: one set of required checks, one version and one changelog.
- Bad: three toolchains (uv, pnpm and cargo) in one checkout, so a full setup installs all three.
- Bad: CI grows with every part and runs everything on every pull request until it has path filters.

### Separate repositories per part

- Good: each repository has one toolchain and a small, fast CI.
- Good: each part can release on its own schedule.
- Bad: a protocol change becomes several pull requests that must merge in order, and `main` of one repository can disagree with another's.
- Bad: shared files (the design tokens, the commit rules, the governance files) need copies or a sync job, and each repository needs its own required checks.

## Decision

Chosen: one monorepo, with `just` as the single entry point, because the parts change together and a change that spans them must land as one.

Every task is a recipe in the `justfile`. Recipes for one part are prefixed `server-`, `web-` and `desktop-`, and aggregate recipes such as `just check` run them together. CI calls the same recipes, so passing locally and passing in CI mean the same thing.

## Consequences

- Good: a cross-part change is atomic. It is reviewed, checked and reverted as one commit.
- Good: one CI workflow and one set of required checks on `main`: `CI passed` gathers every job, alongside Docs, Security passed and the repository checks.
- Good: one version for every part (all are `0.0.0` today) and one changelog, from the first release in P1.
- Bad: contributors install uv, pnpm and a Rust toolchain for a full setup. `just setup` installs the dependencies of all three from their lockfiles.
- Bad: CI runs every job on every pull request. It has no path filters today. As it grows, jobs will need them to skip parts a change does not touch, without weakening the required checks.
- Bad: three lockfiles and four tool pins to keep current. Each is pinned once, in its own file, and never twice: Python packages in `server/uv.lock`, web packages in `web/pnpm-lock.yaml`, crates in `desktop/src-tauri/Cargo.lock`, and the tools themselves in `server/pyproject.toml`, `web/package.json`, `desktop/rust-toolchain.toml` and `.just-version`. Recipes install with `--locked` or `--frozen-lockfile`, so a lockfile out of step with its manifest fails instead of changing silently.
- Watch: CI time per pull request. When the slowest required job blocks small changes for long, add path filters.

## Links

- `justfile`, `.github/workflows/ci.yml` and `.github/repo-settings/ruleset-main.json` in this repository.
- [uv: the lockfile](https://docs.astral.sh/uv/concepts/projects/layout/#the-lockfile) and [`--locked`](https://docs.astral.sh/uv/concepts/projects/sync/), checked 12 Dec 2026.
- [pnpm install `--frozen-lockfile`](https://pnpm.io/cli/install#--frozen-lockfile), checked 12 Dec 2026.
- [cargo build `--locked`](https://doc.rust-lang.org/cargo/commands/cargo-build.html), checked 12 Dec 2026.
