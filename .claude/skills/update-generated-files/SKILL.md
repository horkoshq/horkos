---
name: update-generated-files
description: Rerun the command that writes each generated file, and never edit one by hand. Use once a change is written, when it touched what a generated file is built from, such as a module or docstring, a config model, the error catalogue, a dependency, a role or a design copy.
---

# Update generated files

Some files in the repository are written by a command from other files. Each is listed with its
command in `.horkos/generated.txt`, and `horkos check generated` reruns every command and fails
on a difference, so a stale or hand-edited one fails CI.

## Read first

- `.horkos/generated.txt`: the list, and each entry's command.
- [Definition of done](../../../CONTRIBUTING.md#definition-of-done), on the 500-line rule's
  exemption and on `horkos check generated`.

## Steps

1. Find what you changed in the left column below, and run the command beside it, from the
   repository root.
2. Run `just check-generated`. It reruns every command and fails on any file that differs from
   what's committed. It may change your working tree and never reverts it: its output says how to
   restore a file with `git restore`.
3. Read the diff of each generated file: it should change only where your change does.
4. Commit the generated files with the change that caused them, in the same commit.
5. A new generated file gets its own line in `.horkos/generated.txt`, `<glob> | <command>`, with
   a comment above it saying what writes it and why it's never edited by hand.

## You changed X, rerun Y

| You changed | Rerun | It writes |
| --- | --- | --- |
| A module, a package's docstring or reading order, a web or desktop file's leading comment | `just code-map` | `docs/contributing/code-map/` |
| A config model in `server/src/horkos/config/` | `just config-docs` | `docs/schema/horkos.schema.json`, `docs/reference/configuration.md` |
| An error code in `server/src/horkos/errors/`, or a log event in `server/src/horkos/logs/` | `uv run --project server --locked python -m horkos.errors.docs` | `docs/reference/errors.md`, `docs/reference/log-events.md` |
| A dependency in `server/pyproject.toml` | `uv --directory server lock` | `server/uv.lock` |
| A dependency in `web/package.json` | `pnpm --dir web install --lockfile-only --no-frozen-lockfile` | `web/pnpm-lock.yaml` |
| A crate in `desktop/src-tauri/Cargo.toml` | the cargo line in `.horkos/generated.txt`, run in `desktop/` | `desktop/src-tauri/Cargo.lock` |
| A role in `templates/roles/` | `just roles-copy` | the package's, the examples' and the docs site's copies |
| The sample story in `server/src/horkos/sample/` | `just sample-manifest` | `server/tests/data/sample_repo_manifest.json`, `docs/reference/sample-situations.md` |
| An engine contract rule in `server/src/horkos/engines/contract/` | `uv run --no-project python scripts/engine_rules.py` | `docs/reference/engine-rules.md` |
| `design/`, after an export | `uv run --no-project python scripts/copy-design-data.py` and `uv run --no-project python scripts/copy-docs-assets.py` | `server/src/horkos/data/`, `docs/assets/brand/` |
| The root `LICENSE` or `NOTICE` | `uv run --no-project python scripts/copy-license-files.py` | `server/LICENSE`, `server/NOTICE` |

## Done when

- `just check-generated` passes, and `git status` is clean after it.
- Each generated file is committed beside the change it comes from.
