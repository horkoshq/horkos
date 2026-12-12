#!/usr/bin/env python3
"""Copy the design files the CLI reads into the server package, byte for byte.

The `horkos` command reads the state vocabulary and the CLI banners from the design system. The
wheel can only ship files inside the `horkos` package, so this copies them from design/ into
server/src/horkos/data/, unchanged. Each copy is listed in .horkos/generated.txt with this command,
so `horkos check generated` fails if a copy no longer matches its source.

Standard library only, so it runs the same on Linux, macOS and Windows:

    uv run --no-project python scripts/copy-design-data.py
"""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "server" / "src" / "horkos" / "data"

# Source in design/, file name in the package. Never edit design/: change the export instead.
COPIES = (
    ("design/tokens/states.json", "states.json"),
    ("design/assets/cli/banner.txt", "banner.txt"),
    ("design/assets/cli/banner-compact.txt", "banner-compact.txt"),
)


def main() -> int:
    TARGET.mkdir(parents=True, exist_ok=True)
    for source, name in COPIES:
        path = ROOT / source
        if not path.is_file():
            print(f"error: {source} is missing.", file=sys.stderr)
            print("fix: restore it from git, then run this script again.", file=sys.stderr)
            return 1
        shutil.copyfile(path, TARGET / name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
