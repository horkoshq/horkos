#!/usr/bin/env python3
"""Copy the third-party files the docs site serves from web/node_modules into docs/assets/vendor/.

The docs site loads nothing from a third party, so the Mermaid script that draws its diagrams is
served from the site itself. Its only pin is @mermaid-js/tiny in web/package.json, locked in
web/pnpm-lock.yaml: `just web-setup` installs it, and `just docs` and `just docs-build` run this
script first. The copies are byte for byte and gitignored, so they never drift from the lockfile
and never reach a commit. docs/assets/vendor/README.md says the same for readers of the folder.

Standard library only, so it runs the same on Linux, macOS and Windows:

    uv run --no-project python scripts/copy-docs-vendor.py
"""

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "web" / "node_modules" / "@mermaid-js" / "tiny"
TARGET = ROOT / "docs" / "assets" / "vendor" / "mermaid"

# Paths in the package, copied flat into TARGET. The tiny build is Mermaid's single-file browser
# build without mindmap, architecture and KaTeX, and without elkjs, whose EPL-2.0 the licence
# policy doesn't allow. Its licence and third-party notices travel with it.
COPIES = {
    "dist/mermaid.tiny.js": "mermaid.tiny.js",
    "LICENSE": "LICENSE",
    "THIRD_PARTY_NOTICES": "THIRD_PARTY_NOTICES",
}


def main() -> int:
    missing = [path for path in COPIES if not (PACKAGE / path).is_file()]
    if missing:
        for path in missing:
            print(f"error: web/node_modules/@mermaid-js/tiny/{path} is missing.", file=sys.stderr)
        print(
            "fix: install the web dependencies with `just web-setup`, which runs "
            "`pnpm --dir web install --frozen-lockfile`.",
            file=sys.stderr,
        )
        return 1
    # Start clean, so a file dropped from COPIES doesn't linger on the site.
    if TARGET.exists():
        shutil.rmtree(TARGET)
    TARGET.mkdir(parents=True)
    for source, name in COPIES.items():
        shutil.copyfile(PACKAGE / source, TARGET / name)
    version = json.loads((PACKAGE / "package.json").read_text(encoding="utf-8"))["version"]
    print(f"Copied Mermaid {version} into docs/assets/vendor/mermaid/.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
