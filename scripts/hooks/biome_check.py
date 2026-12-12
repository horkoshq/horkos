"""Runs the Biome version pinned in web/package.json on the files pre-commit passes in.

pre-commit passes paths relative to the repository root, but `pnpm --dir web exec` runs in web/,
so the leading web/ is removed from each path. Biome skips files it does not handle and exits
cleanly when none of the files is one it checks.

    uv run --no-project python scripts/hooks/biome_check.py <file>...
"""

from __future__ import annotations

import sys

from run_tool import ROOT, run, strip_prefix

BIOME = ["check", "--write", "--files-ignore-unknown=true", "--no-errors-on-unmatched"]


def main(paths: list[str]) -> int:
    if not paths:
        return 0
    web = str(ROOT / "web")
    return run("pnpm", ["--dir", web, "exec", "biome", *BIOME, *strip_prefix(paths, "web/")])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
