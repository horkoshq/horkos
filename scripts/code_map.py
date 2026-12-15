#!/usr/bin/env python3
"""Write the code map, docs/contributing/code-map/, from the code itself, so it's never stale.

The map gives every person and coding agent one place to learn where things are: an index of
every server package (what it's for, what it depends on, what uses it, its tests), one page per
package with its modules in reading order, the top-level modules, and the web and desktop files.
scripts/code_map_read.py and scripts/code_map_files.py read the code; scripts/code_map_index.py
and scripts/code_map_write.py write the pages. None imports Horkos: the source is parsed, never
run, so this needs no environment.

The pages are listed in .horkos/generated.txt with this command, so `horkos check generated`
fails when the code's shape changes without it. This command:
- refuses, with exit 1, a Python module with no docstring and a web or desktop source file with no
  leading comment, naming each file and the fix: every source file says what it is first;
- writes every page with LF line endings in UTF-8, the same tree always giving the same bytes;
- removes any file in that folder it didn't write, so a deleted package leaves no stale page, and
  touches nothing outside it.

Standard library only, so it runs the same on Linux, macOS and Windows:

    uv run --no-project python scripts/code_map.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from code_map_files import read_files
from code_map_index import index_page
from code_map_read import CodeMapError, read_code
from code_map_write import modules_page, nav, package_page

ROOT = Path(__file__).resolve().parent.parent
FOLDER = "docs/contributing/code-map"
_REPO_URL = re.compile(r"^repo_url:\s*(?P<url>\S+)\s*$", re.MULTILINE)


def repo_url(root: Path) -> str:
    """repo_url from mkdocs.yml, where the docs site takes its edit links from."""
    found = _REPO_URL.search((root / "mkdocs.yml").read_text(encoding="utf-8"))
    if not found:
        raise CodeMapError(["mkdocs.yml: no repo_url. Fix: set it to the repository's URL."])
    return found["url"].rstrip("/")


def pages(root: Path) -> dict[str, str]:
    """Every file of the map, by name in FOLDER, as its text."""
    problems: list[str] = []
    files, tests = read_files(root, problems)
    code = read_code(root, problems)
    repo = repo_url(root)
    written = {"index.md": index_page(repo, code, files, tests), ".nav.yml": nav(code)}
    for package in code.packages[1:]:
        if "/" not in package.path:
            written[f"{package.path}.md"] = package_page(repo, code, package.path)
    written["modules.md"] = modules_page(repo, code)
    return written


def write(root: Path, written: dict[str, str]) -> None:
    """Write each page that changed, and remove every other file in FOLDER."""
    folder = root / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in written.items():
        path = folder / name
        if not path.is_file() or path.read_bytes() != text.encode("utf-8"):
            path.write_text(text, encoding="utf-8", newline="\n")
    for path in folder.iterdir():
        if path.is_file() and path.name not in written:
            path.unlink()


def main(root: Path = ROOT) -> int:
    try:
        written = pages(root)
    except CodeMapError as error:
        print("error: the code map can't be written. Fix each file below:", file=sys.stderr)
        for problem in error.args[0]:
            print(f"  {problem}", file=sys.stderr)
        print("Then run `just code-map` again.", file=sys.stderr)
        return 1
    write(root, written)
    return 0


if __name__ == "__main__":
    sys.exit(main())
