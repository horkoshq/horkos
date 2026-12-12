#!/usr/bin/env python3
"""Copy the design files the docs site serves into docs/assets/brand/, byte for byte.

The docs site uses the design system's tokens, fonts, logos and social preview, and serves every
asset itself: nothing loads from a third party. Zensical only publishes files inside docs/, so this
copies them from design/ unchanged, keeping their folder layout. That keeps the relative font
paths in tokens/css/fonts.css (`../../fonts/`) working without an edit. Each copy is listed in
.horkos/generated.txt with this command, so `horkos check generated` fails if a copy no longer
matches its source.

Standard library only, so it runs the same on Linux, macOS and Windows:

    uv run --no-project python scripts/copy-docs-assets.py
"""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "design"
TARGET = ROOT / "docs" / "assets" / "brand"

# Paths under design/, copied to the same path under docs/assets/brand/. Never edit design/:
# change the export instead. The fonts ship with their licences, as the SIL OFL asks.
COPIES = (
    "tokens/css/fonts.css",
    "tokens/css/primitives.css",
    "tokens/css/theme-light.css",
    "tokens/css/theme-dark.css",
    "tokens/css/theme-hc-light.css",
    "tokens/css/theme-hc-dark.css",
    "tokens/css/scale.css",
    "fonts/atkinson-hyperlegible-next-latin-wght-normal.woff2",
    "fonts/atkinson-hyperlegible-next-latin-ext-wght-normal.woff2",
    "fonts/atkinson-hyperlegible-next-latin-wght-italic.woff2",
    "fonts/atkinson-hyperlegible-next-latin-ext-wght-italic.woff2",
    "fonts/atkinson-hyperlegible-mono-latin-wght-normal.woff2",
    "fonts/atkinson-hyperlegible-mono-latin-ext-wght-normal.woff2",
    "licenses/atkinson-hyperlegible-next-OFL.txt",
    "licenses/atkinson-hyperlegible-mono-OFL.txt",
    "assets/logos/favicon.svg",
    "assets/logos/mark-on-dark.svg",
    "assets/logos/lockup.svg",
    "assets/logos/lockup-on-dark.svg",
    "assets/social/social-preview.png",
)


def main() -> int:
    missing = [path for path in COPIES if not (SOURCE / path).is_file()]
    if missing:
        for path in missing:
            print(f"error: design/{path} is missing.", file=sys.stderr)
        print("fix: restore it from git, then run this script again.", file=sys.stderr)
        return 1
    # Start clean, so a file dropped from COPIES doesn't linger on the site.
    if TARGET.exists():
        shutil.rmtree(TARGET)
    for path in COPIES:
        target = TARGET / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SOURCE / path, target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
