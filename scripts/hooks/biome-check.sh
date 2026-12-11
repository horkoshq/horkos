#!/usr/bin/env bash
# Runs the Biome version pinned in web/package.json on the files pre-commit passes in.
# pre-commit passes paths relative to the repository root, but `pnpm --dir web exec` runs in web/,
# so the leading web/ is removed from each path. Biome skips files it does not handle and exits
# cleanly when none of the files is one it checks.
set -euo pipefail

if [[ $# -eq 0 ]]; then
  exit 0
fi

exec pnpm --dir web exec biome check --write \
  --files-ignore-unknown=true --no-errors-on-unmatched \
  "${@#web/}"
