"""Finds the variables in a role file's text: `{{ name }}`, outside code only.

A role file is Markdown, and its code samples must reach the agent exactly as written: a JSON
example, a shell line, or a workflow's `${{ github.sha }}`. So `{{` is read as a variable only
outside code, as markdown_code finds it. Outside code, `\\{{` writes a literal `{{`; inside code
it's left as it is, backslash and all. A `{{` outside code must be closed by `}}` on its line.
"""

import re
from dataclasses import dataclass

from horkos.templates.markdown_code import code_segments

NAME = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*")
"""A variable's name: lowercase words joined by dots, such as agent.model."""


@dataclass(frozen=True)
class Placeholder:
    """One `{{ name }}` outside code, and where it starts: line and column count from 1."""

    name: str
    line: int
    column: int


@dataclass(frozen=True)
class SyntaxProblem:
    """A `{{` outside code that isn't a variable: unclosed, or with no name inside."""

    code: str
    message: str
    fix: str
    line: int
    column: int


@dataclass(frozen=True)
class Scanned:
    """A text cut into plain pieces and placeholders, in order, and the problems found. The
    plain pieces already hold every escape as the literal `{{` it writes."""

    pieces: tuple[str | Placeholder, ...]
    problems: tuple[SyntaxProblem, ...]

    @property
    def placeholders(self) -> tuple[Placeholder, ...]:
        return tuple(piece for piece in self.pieces if isinstance(piece, Placeholder))


def scan(text: str, *, first_line: int = 1) -> Scanned:
    """Cut `text` into plain pieces and placeholders. `first_line` is the file's line number of
    the text's first line, so positions match the file when the text is a role file's body."""
    pieces: list[str | Placeholder] = []
    problems: list[SyntaxProblem] = []
    for offset, segment, is_code in code_segments(text):
        if is_code:
            pieces.append(segment)
        else:
            _scan_prose(segment, _Place(text, offset, first_line), pieces, problems)
    return Scanned(tuple(pieces), tuple(problems))


@dataclass(frozen=True)
class _Place:
    """Turns an offset in a segment into a line and column of the whole text."""

    text: str
    start: int
    first_line: int

    def at(self, index: int) -> tuple[int, int]:
        offset = self.start + index
        line_start = self.text.rfind("\n", 0, offset) + 1
        return self.first_line + self.text.count("\n", 0, offset), offset - line_start + 1


def _scan_prose(
    prose: str, place: _Place, pieces: list[str | Placeholder], problems: list[SyntaxProblem]
) -> None:
    plain, index = "", 0
    while (found := prose.find("{{", index)) != -1:
        if found > index and prose[found - 1] == "\\":
            plain += prose[index : found - 1] + "{{"
            index = found + 2
            continue
        plain += prose[index:found]
        line, column = place.at(found)
        end_of_line = prose.find("\n", found)
        close = prose.find("}}", found + 2, None if end_of_line == -1 else end_of_line)
        if close == -1:
            fix = "Close it with }} on the same line, or write \\{{ for a literal {{."
            problems.append(
                SyntaxProblem("unclosed_variable", "This {{ isn't closed.", fix, line, column)
            )
            plain, index = plain + "{{", found + 2
            continue
        inside = prose[found + 2 : close]
        if NAME.fullmatch(inside.strip()) is None:
            message = f"{{{{{inside}}}}} doesn't hold a variable's name."
            fix = "Write a name, such as {{ project.name }}, or \\{{ for a literal {{."
            problems.append(SyntaxProblem("not_a_variable", message, fix, line, column))
            plain += prose[found : close + 2]
        else:
            if plain:
                pieces.append(plain)
            plain = ""
            pieces.append(Placeholder(inside.strip(), line, column))
        index = close + 2
    plain += prose[index:]
    if plain:
        pieces.append(plain)
