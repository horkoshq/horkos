---
name: verify-tool-docs
description: Read the current docs of a tool, library or standard, and record the source and the date beside the code that relies on it. Use before you configure a tool, change a version, or write code that depends on what a library, an RFC or a draft says.
---

# Verify tool docs

What you remember about a tool goes stale. The repository records what it relied on, and when,
beside the code that relies on it, so a reviewer can read the same page.

## Read first

- The last of [the hard rules in AGENTS.md](../../../AGENTS.md#hard-rules).
- [Security checks](../../../CONTRIBUTING.md#security-checks), which ends with the tool versions
  updated by hand.
- Sources recorded well: the docstrings of `server/src/horkos/server/file_routes.py` and
  `server/src/horkos/files/errors.py`, and the property test profiles in
  `server/tests/conftest.py`.

## Steps

1. Read the docs for the version the repository pins, from the table below, not the newest you
   remember. Quote a line that decides the design, as `server/src/horkos/files/errors.py` quotes
   RFC 9110.
2. Record it where it's used: "Sources, checked" with the date and the URL, in the docstring or
   comment. For a draft, name its revision, as `server/src/horkos/server/file_upload.py` does.
3. Where the docs and the spec disagree, follow the spec, and say so beside the code and in the
   pull request, as #48 did.
4. List the same sources with their dates in the pull request body, as #53's does.
5. To change a version, change its one pin below. A version updated by hand goes in a pull
   request of its own, as Security checks says.

## Where each pin lives

| Tool | Its one pin |
| --- | --- |
| Python packages, the docs site's builder, Ruff, Pyright, pytest | `server/uv.lock`, from `server/pyproject.toml` |
| Python itself, and uv | `requires-python` and `required-version` in `server/pyproject.toml` |
| Web packages | `web/pnpm-lock.yaml`, from `web/package.json` |
| pnpm | `packageManager` in `web/package.json` |
| Node.js | `web/.node-version` |
| Rust, rustfmt and Clippy | `desktop/rust-toolchain.toml` |
| Crates | `desktop/src-tauri/Cargo.lock` |
| just | `.just-version`, with its checksums in `.just-checksums` |
| age | `.age-version`, with its checksums in `.age-checksums` |
| The pre-commit hooks | `.pre-commit-config.yaml` |
| pre-commit itself | `pre_commit` in the `justfile` |
| Workflow actions | each `uses:` line in `.github/workflows/`, by commit |

## Done when

- Every outside fact the change relies on has its source and its date beside it.
- `git diff main` adds no second version of any tool.

## Mistakes seen before

- `pathlib`'s `mkdir(mode=..., parents=True)` makes the missing parents "with the default
  permissions without taking mode into account", so the folders above a private folder came out
  0755 until #51 read the docs and fixed it.
- Python 3.13 warns about an SQLite connection left open, and the tests treat warnings as
  errors: #38 found it in CI, not before.
- A draft isn't a standard: #48 checked the Idempotency-Key draft's latest revision, and wrote
  down that Horkos answers 409 where the draft suggests 422.
