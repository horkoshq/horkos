#!/usr/bin/env bash
# Runs a command with GitHub Actions workflow commands turned off, so that nothing in its output,
# such as a file name, a test name or a diff from a pull request, is read as a workflow command.
# They come back on when the command ends, however it ends. CI runs every step that runs project
# code through it, for example: scripts/ci/without-workflow-commands.sh just server-test
#
# It stays in bash on purpose: it runs only on GitHub's hosted runners, and every one has bash,
# Windows runners included. Nothing a contributor runs locally calls it. See
# docs/get-started/platforms.md.
set -euo pipefail

if [[ $# -eq 0 ]]; then
  echo "usage: $0 <command> [<argument>...]" >&2
  exit 2
fi

token="$(openssl rand -hex 16)"
echo "::stop-commands::${token}"
trap 'echo "::${token}::"' EXIT
"$@"
