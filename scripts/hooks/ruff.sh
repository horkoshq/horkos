#!/usr/bin/env bash
# Runs the Ruff version pinned in server/uv.lock with the arguments and files pre-commit passes in.
# pre-commit passes paths relative to the repository root, but `uv --directory server` runs in
# server/, so the leading server/ is removed from each argument. Ruff's own flags are unchanged.
set -euo pipefail

exec uv --directory server run --locked ruff "${@#server/}"
