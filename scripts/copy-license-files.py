#!/usr/bin/env python3
"""Copy LICENSE and NOTICE from the repository root into server/, byte for byte.

The Python package ships both files in its wheel and sdist. uv_build reads `license-files` only
from inside the project directory: a path with `..` is refused, so server/pyproject.toml cannot
name the root files. Symlinks would work on Linux and macOS, but Windows checkouts often turn them
into small text files holding the target's path. So server/ keeps plain copies, written by this
script and listed in .horkos/generated.txt with it, and `horkos check generated` fails if a copy
no longer matches the root file.

Standard library only, so it runs the same on Linux, macOS and Windows:

    uv run --no-project python scripts/copy-license-files.py
"""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "server"

# Edit the root files only. The copies in server/ are rewritten from them.
NAMES = ("LICENSE", "NOTICE")


def main() -> int:
    for name in NAMES:
        source = ROOT / name
        if not source.is_file():
            print(f"error: {name} is missing at the repository root.", file=sys.stderr)
            print("fix: restore it from git, then run this script again.", file=sys.stderr)
            return 1
        target = TARGET / name
        # A symlink left from an older checkout would be written through, changing the root file.
        if target.is_symlink():
            target.unlink()
        shutil.copyfile(source, target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
