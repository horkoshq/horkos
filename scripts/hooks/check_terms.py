"""pre-push hook: runs `horkos check terms` on exactly what this push publishes. See "Private term
scan" in CONTRIBUTING.md. With no private term list set, horkos prints one notice and passes, so
contributors without a list are never blocked.

pre-commit reads git's pre-push lines itself and, for the first ref that has commits to push,
sets (pre_commit/commands/hook_impl.py, _pre_push_ns):
  - an update: PRE_COMMIT_FROM_REF, the commit the remote has, and PRE_COMMIT_TO_REF, the one
    being pushed;
  - a new branch whose history the remote partly has: PRE_COMMIT_FROM_REF is the parent of the
    first commit the remote lacks;
  - a first push, whose history reaches a root commit the remote lacks: no FROM or TO ref, so
    the whole history of PRE_COMMIT_LOCAL_BRANCH is scanned;
  - a deleted branch: pre-commit skips that ref, and runs no hook at all when a push only
    deletes, since a deletion publishes nothing.
PRE_COMMIT_LOCAL_BRANCH and PRE_COMMIT_REMOTE_BRANCH, the branch names, are scanned as well.
pre-commit passes only the first ref of a push that names several (`git push origin a b`,
`--all`, `--tags`), and it has already read git's list of refs, so this script can't see the
others: with a list set, push one branch at a time.
Run by hand with no refs set, it scans the working tree and the current branch name.

    uv run --no-project python scripts/hooks/check_terms.py
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping

from run_tool import ROOT, run


def terms_args(env: Mapping[str, str]) -> list[str]:
    """The arguments for `horkos check terms`, from the refs pre-commit set in `env`."""
    from_ref = env.get("PRE_COMMIT_FROM_REF", "")
    to_ref = env.get("PRE_COMMIT_TO_REF", "")
    local = env.get("PRE_COMMIT_LOCAL_BRANCH", "")
    remote = env.get("PRE_COMMIT_REMOTE_BRANCH", "")
    args: list[str] = []
    if from_ref and to_ref:
        args += ["--range", f"{from_ref}..{to_ref}"]
    elif local:
        args += ["--range", local]
    for name in (local, remote):
        if name:
            args += ["--name", name]
    return args


def main() -> int:
    server = str(ROOT / "server")
    horkos = ["--directory", server, "run", "--locked", "horkos", "check", "terms"]
    return run("uv", [*horkos, *terms_args(os.environ)])


if __name__ == "__main__":
    sys.exit(main())
