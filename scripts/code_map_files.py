"""Read the web and desktop source files for the code map: each file's path and what it is.

Every source file says what it is in its first lines, and the map shows that line:
- Rust (`desktop/src-tauri/src/`, `.rs`): the first `//!` or `//` line. `//!` is an inner doc
  comment, which documents the item it's in, so at the top of a file the file itself (the rustdoc
  book, checked 2026-12-14).
- TypeScript (`web/src/`, `.ts` and `.tsx`): the first line of a leading `//` comment or
  `/* … */` block. Either is an ordinary comment. Biome keeps a comment at the top of a file in
  place and never sorts imports across it (biomejs.dev, organize imports, checked 2026-12-14).
- CSS (`web/src/`, `.css`): the first line of a leading `/* … */` block.

Test files (`*.test.*` and `*.spec.*`) are listed by name only. Any other file without a leading
comment is a problem, named by its path with the fix.
"""

from __future__ import annotations

from pathlib import Path

from code_map_read import shorten

# Each folder, and the comment styles each suffix allows there: `/` a line, `*` a block.
FRONTS = (
    ("web/src", {".ts": "/*", ".tsx": "/*", ".css": "*"}),
    ("desktop/src-tauri/src", {".rs": "/"}),
)
COMMENT_FIX = "no leading comment. Fix: open it with a one-line comment that says what it is."


def comment(text: str, styles: str) -> str:
    """The first line of the leading comment in one of `styles`, or "" when there is none."""
    head = text.lstrip()
    if head.startswith("//") and "/" in styles:
        line = head.splitlines()[0].lstrip("/!")
    elif head.startswith("/*") and "*" in styles:
        lines = (each.strip(" *") for each in head[2:].partition("*/")[0].splitlines())
        line = next((each for each in lines if each), "")
    else:
        return ""
    return shorten(" ".join(line.split()))


def read_files(root: Path, problems: list[str]) -> tuple[list[tuple[str, str]], list[str]]:
    """Each source file with its summary, and the test files, adding to `problems`."""
    files: list[tuple[str, str]] = []
    tests: list[str] = []
    for base, styles in FRONTS:
        found = (p for p in (root / base).rglob("*") if p.is_file() and p.suffix in styles)
        for path in sorted(found, key=lambda p: p.relative_to(root).as_posix()):
            name = path.relative_to(root).as_posix()
            if ".test." in path.name or ".spec." in path.name:
                tests.append(name)
            elif text := comment(path.read_text(encoding="utf-8"), styles[path.suffix]):
                files.append((name, text))
            else:
                problems.append(f"{name}: {COMMENT_FIX}")
    return files, tests
