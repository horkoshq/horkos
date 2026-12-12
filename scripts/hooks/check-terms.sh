#!/usr/bin/env bash
# pre-push hook: runs `horkos check terms` on exactly what this push publishes. See "Private term
# scan" in CONTRIBUTING.md. With no private term list set, horkos prints one notice and passes, so
# contributors without a list are never blocked.
#
# pre-commit reads git's pre-push lines itself and, for the first ref that has commits to push,
# sets (pre_commit/commands/hook_impl.py, _pre_push_ns):
#   - an update: PRE_COMMIT_FROM_REF, the commit the remote has, and PRE_COMMIT_TO_REF, the one
#     being pushed;
#   - a new branch whose history the remote partly has: PRE_COMMIT_FROM_REF is the parent of the
#     first commit the remote lacks;
#   - a first push, whose history reaches a root commit the remote lacks: no FROM or TO ref, so
#     the whole history of PRE_COMMIT_LOCAL_BRANCH is scanned;
#   - a deleted branch: pre-commit skips that ref, and runs no hook at all when a push only
#     deletes, since a deletion publishes nothing.
# PRE_COMMIT_LOCAL_BRANCH and PRE_COMMIT_REMOTE_BRANCH, the branch names, are scanned as well.
# pre-commit passes only the first ref of a push that names several (`git push origin a b`,
# `--all`, `--tags`), and it has already read git's list of refs, so this script can't see the
# others: with a list set, push one branch at a time.
# Run by hand with no refs set, it scans the working tree and the current branch name.
set -euo pipefail

args=()
if [[ -n "${PRE_COMMIT_FROM_REF:-}" && -n "${PRE_COMMIT_TO_REF:-}" ]]; then
  args+=(--range "${PRE_COMMIT_FROM_REF}..${PRE_COMMIT_TO_REF}")
elif [[ -n "${PRE_COMMIT_LOCAL_BRANCH:-}" ]]; then
  args+=(--range "${PRE_COMMIT_LOCAL_BRANCH}")
fi
for name in "${PRE_COMMIT_LOCAL_BRANCH:-}" "${PRE_COMMIT_REMOTE_BRANCH:-}"; do
  if [[ -n "$name" ]]; then
    args+=(--name "$name")
  fi
done

# The empty-array form keeps bash 3.2, as macOS ships it, happy under `set -u`.
exec uv --directory server run --locked horkos check terms ${args[@]+"${args[@]}"}
