"""Runs the Ruff version pinned in server/uv.lock with the arguments and files pre-commit passes in.

pre-commit passes paths relative to the repository root, but `uv --directory server` runs in
server/, so the leading server/ is removed from each argument. Ruff's own flags are unchanged.

    uv run --no-project python scripts/hooks/ruff.py check --fix --force-exclude <file>...
"""

from __future__ import annotations

import sys

from run_tool import ROOT, run, strip_prefix


def main(args: list[str]) -> int:
    ruff = ["--directory", str(ROOT / "server"), "run", "--locked", "ruff"]
    return run("uv", [*ruff, *strip_prefix(args, "server/")])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
