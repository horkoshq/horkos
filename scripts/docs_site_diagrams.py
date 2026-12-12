"""Check that every Mermaid diagram the docs site draws has a title and a description.

A screen reader announces a diagram by its title and description, which Mermaid writes into the
SVG from the diagram's `accTitle` and `accDescr` lines (https://mermaid.js.org/config/accessibility.html).
A diagram without them is an unnamed picture. `scripts/docs_site.py build` runs this on every
Markdown file the site reads before building, and fails naming the file and the line of each
diagram that misses one.

Standard library only, so the tests run it without the docs group.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

# A fence opens with three or more backticks or tildes, at any indent, since superfences allows
# fences inside tabs, admonitions and lists. The info string's first word is the language.
_OPEN = re.compile(r"^(?P<indent>[ \t]*)(?P<fence>`{3,}|~{3,})[ \t]*(?P<info>[^\s`]*)")
_ACC_TITLE = re.compile(r"^\s*accTitle\s*:\s*\S")
# One line, `accDescr: text`, or a block, `accDescr { ... }`.
_ACC_DESCR = re.compile(r"^\s*accDescr\s*(:\s*\S|\{)")
# A snippet include, `--8<-- "path"`: the site reads that file too.
_INCLUDE = re.compile(r'^\s*-{2}8<-{2}\s+"(?P<path>[^"]+)"\s*$')


@dataclass(frozen=True)
class Diagram:
    """A Mermaid block: the line its fence opens on, counted from 1, and its source lines."""

    line: int
    body: tuple[str, ...]


@dataclass(frozen=True)
class Problem:
    path: str
    line: int
    missing: tuple[str, ...]

    def __str__(self) -> str:
        names = " and ".join(self.missing)
        return f"{self.path}:{self.line}: this Mermaid diagram has no {names}"


def mermaid_blocks(text: str) -> Iterator[Diagram]:
    """Each fenced ```mermaid block in `text`, skipping any inside a longer or other fence."""
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        opened = _OPEN.match(lines[index])
        if not opened:
            index += 1
            continue
        fence = opened["fence"]
        language = opened["info"].lstrip("{.").rstrip("}").lower()
        close = re.compile(rf"^[ \t]*{re.escape(fence[0])}{{{len(fence)},}}[ \t]*$")
        start = index
        index += 1
        while index < len(lines) and not close.match(lines[index]):
            index += 1
        if language == "mermaid":
            yield Diagram(line=start + 1, body=tuple(lines[start + 1 : index]))
        index += 1


def missing(diagram: Diagram) -> tuple[str, ...]:
    """The accessibility lines `diagram` lacks: accTitle, accDescr, both or neither."""
    names: list[str] = []
    if not any(_ACC_TITLE.match(line) for line in diagram.body):
        names.append("accTitle")
    if not any(_ACC_DESCR.match(line) for line in diagram.body):
        names.append("accDescr")
    return tuple(names)


def check_text(path: str, text: str) -> list[Problem]:
    problems: list[Problem] = []
    for diagram in mermaid_blocks(text):
        lacking = missing(diagram)
        if lacking:
            problems.append(Problem(path=path, line=diagram.line, missing=lacking))
    return problems


def site_sources(root: Path, docs_dir: str = "docs") -> list[Path]:
    """Every Markdown file in docs_dir, and every file they include with a snippet line."""
    pages = sorted((root / docs_dir).rglob("*.md"))
    included: set[Path] = set()
    for page in pages:
        included.update(_includes(root, page.read_text(encoding="utf-8").splitlines()))
    return pages + sorted(included - set(pages))


def _includes(root: Path, lines: Iterable[str]) -> Iterator[Path]:
    for line in lines:
        found = _INCLUDE.match(line)
        if found and (root / found["path"]).is_file():
            yield root / found["path"]


def check_sources(root: Path, docs_dir: str = "docs") -> list[Problem]:
    """Every Mermaid diagram the site draws that lacks an accTitle or an accDescr."""
    problems: list[Problem] = []
    for path in site_sources(root, docs_dir):
        relative = path.relative_to(root).as_posix()
        problems.extend(check_text(relative, path.read_text(encoding="utf-8")))
    return problems
