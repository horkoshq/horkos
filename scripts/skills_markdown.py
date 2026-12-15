"""Read a skill's Markdown body for scripts/skills_check.py: its recipes, its paths and its links.

Standard library only. A line inside a fenced code block, fences included, is code: only its
`just` recipes are checked. Outside code, each inline code span is checked for a recipe and for a
path, and each Markdown link for its target:

- `just <recipe>` names a recipe in the list `just --summary` gave;
- a span that starts with a top-level folder or file of the repository, such as `server/` or
  `CONTRIBUTING.md`, names a path that exists, a trailing `/` meaning a folder. A span holding
  `<`, `*` or `{` is a pattern and one holding a space is a command: both are left alone;
- a relative link leads to a file or folder, relative to the skill's file, and an anchor into a
  Markdown file names one of its headings, as the usual heading anchors are made: lowercase, every
  character but letters, digits, `_`, `-` and spaces dropped, spaces made `-`, and a repeated
  heading numbered `-1`, `-2` and on. A link with a scheme, such as `https:`, is left alone.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

FENCE = re.compile(r"\s*(```|~~~)")
SPAN = re.compile(r"`([^`\n]+)`")
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
RECIPE = re.compile(r"(?<![\w-])just +([a-z][\w-]*)")


def problem(where: str, error: str, fix: str) -> str:
    return f"error: {where}: {error}\nfix: {fix}"


def scan(lines: list[str]) -> Iterator[tuple[int, str, bool]]:
    """Each line's number and text, and whether it's code: in a fenced block, or a fence."""
    inside = False
    for number, line in enumerate(lines, start=1):
        fence = bool(FENCE.match(line))
        inside ^= fence
        yield number, line, inside or fence


def anchors(path: Path) -> set[str]:
    """The anchors of a Markdown file's headings, as the docstring above says they are made."""
    found: set[str] = set()
    counts: dict[str, int] = {}
    for _, line, code in scan(path.read_text(encoding="utf-8").splitlines()):
        if not code and (heading := re.match(r"#{1,6} +(.+?)[ #]*$", line)):
            base = re.sub(r"[^\w\- ]", "", heading[1].lower()).replace(" ", "-")
            counts[base] = counts.get(base, -1) + 1
            found.add(f"{base}-{counts[base]}" if counts[base] else base)
    return found


def exists(root: Path, span: str) -> bool:
    return (root / span).is_dir() if span.endswith("/") else (root / span).exists()


def check_body(path: Path, root: Path, start: int, recipes: set[str]) -> Iterator[str]:
    """The problems of `path`'s lines from index `start` on: unknown recipes, missing paths and
    links that lead nowhere, each named by the file and line, relative to `root`."""
    tops = {each.name for each in root.iterdir()} - {".git"}
    lines = path.read_text(encoding="utf-8").splitlines()
    for number, line, code in scan(lines[start:]):
        at = f"{path.relative_to(root).as_posix()}:{number + start}"
        spans = [line] if code else SPAN.findall(line)
        for recipe in (match[1] for span in spans for match in RECIPE.finditer(span)):
            if recipe not in recipes:
                yield problem(at, f"just {recipe} isn't a recipe.", "name one just lists.")
        if code:
            continue
        for span in spans:
            pattern = any(c in span for c in "<*{ ")
            if not pattern and span.split("/")[0] in tops and not exists(root, span):
                yield problem(at, f"{span} doesn't exist.", "name a path that does.")
        for target in LINK.findall(SPAN.sub("", line)):
            file, _, anchor = target.partition("#")
            dest = path.parent / file if file else path
            if re.match(r"[a-z]+:", file):
                continue
            if not dest.exists():
                yield problem(at, f"the link {target} leads nowhere.", "link a file that exists.")
            elif anchor and dest.suffix == ".md" and anchor not in anchors(dest):
                yield problem(at, f"{dest.name} has no heading #{anchor}.", "link one it has.")
