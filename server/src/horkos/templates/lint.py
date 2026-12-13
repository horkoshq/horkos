"""The role lint: what every role file must be, checked by horkos roles check and the tests.

- its front matter, as front_matter checks it;
- its length: 60 to 180 lines, enough to be specific, short enough to be read whole;
- its sections, as `## ` headings, in this order: Mission (two or three sentences), You own,
  You never, How you work (a numbered list), Definition of done (a `- [ ]` checklist), Stop and
  ask the operator when, and Your team (which holds `{{ team }}`). A specialist role adds its
  own discipline section, such as Review checklist, among them;
- its words, as lint_words checks them: no filler, placeholder, tool name, call or em dash;
- its variables: each closed, and each one the registry has.
"""

import re
from dataclasses import dataclass
from pathlib import PurePath
from typing import Protocol

from horkos.config import ConfigProblem, Source
from horkos.templates.front_matter import split_role
from horkos.templates.lint_words import find_words
from horkos.templates.syntax import scan
from horkos.templates.variables import name_problems

MIN_LINES = 60
MAX_LINES = 180
SECTIONS = (
    "Mission",
    "You own",
    "You never",
    "How you work",
    "Definition of done",
    "Stop and ask the operator when",
    "Your team",
)
"""The sections every role has, in order."""

_HEADING = re.compile(r"## (.+)")
_SENTENCE_END = re.compile(r"[.!?](?=\s|$)")


class _At(Protocol):
    """lint_role's `at`: a problem at a line, with a code, a message and a fix."""

    def __call__(
        self, line: int, code: str, message: str, fix: str | None = None
    ) -> ConfigProblem: ...


@dataclass(frozen=True)
class _Section:
    name: str
    line: int
    text: str


def lint_role(text: str, shown_as: PurePath) -> list[ConfigProblem]:
    """Every problem in `text`, a role file's whole text with LF line endings, which problems
    name as `shown_as`."""
    split = split_role(text, shown_as)
    problems = list(split.problems)

    def at(line: int, code: str, message: str, fix: str | None = None) -> ConfigProblem:
        return ConfigProblem(None, Source.file(shown_as, line, 1), message, fix, code)

    count = len(text.removesuffix("\n").split("\n"))
    if not MIN_LINES <= count <= MAX_LINES:
        message = f"The role is {count} lines. A role runs {MIN_LINES} to {MAX_LINES} lines."
        fix = "Cut what wouldn't change what the agent does." if count > MAX_LINES else None
        problems.append(at(1, "role_length", message, fix or "Say more about how the job is done."))
    sections = _sections(split.body, split.body_line)
    problems.extend(_order_problems(sections, count, at))
    problems.extend(_content_problems(sections, at))
    for found in find_words(text):
        source = Source.file(shown_as, found.line, found.column)
        problems.append(ConfigProblem(None, source, found.message, found.fix, found.code))
    problems.extend(name_problems(scan(split.body, first_line=split.body_line), shown_as))
    return problems


def _sections(body: str, first_line: int) -> list[_Section]:
    """The body's `## ` sections, each with its heading's line and its text."""
    found: list[_Section] = []
    lines = body.split("\n")
    starts = [
        (index, m[1].strip()) for index, line in enumerate(lines) if (m := _HEADING.fullmatch(line))
    ]
    for number, (index, name) in enumerate(starts):
        end = starts[number + 1][0] if number + 1 < len(starts) else len(lines)
        found.append(_Section(name, first_line + index, "\n".join(lines[index + 1 : end])))
    return found


def _order_problems(sections: list[_Section], end_line: int, at: _At) -> list[ConfigProblem]:
    """Each required section that is missing, placed at the heading it belongs before or at
    `end_line`, and each that comes before one it should follow."""
    problems: list[ConfigProblem] = []
    names = [section.name for section in sections]
    previous = -1
    for wanted in SECTIONS:
        if wanted not in names:
            message = f"The role has no {wanted} section."
            fix = f"Add ## {wanted}, in this order: {', '.join(SECTIONS)}."
            later = SECTIONS[SECTIONS.index(wanted) + 1 :]
            line = next((each.line for each in sections if each.name in later), end_line)
            problems.append(at(line, "missing_section", message, fix))
            continue
        index = names.index(wanted)
        if index < previous:
            message = f"{wanted} comes before {names[previous]}, out of order."
            problems.append(
                at(sections[index].line, "section_order", message, f"Order: {', '.join(SECTIONS)}.")
            )
        previous = max(previous, index)
    return problems


def _content_problems(sections: list[_Section], at: _At) -> list[ConfigProblem]:
    problems: list[ConfigProblem] = []
    by_name = {section.name: section for section in sections}
    if (mission := by_name.get("Mission")) is not None:
        sentences = len(_SENTENCE_END.findall(mission.text))
        if not 2 <= sentences <= 3:
            message = f"The mission is {sentences} sentences. Say it in two or three."
            problems.append(at(mission.line, "mission_length", message))
    rules = (
        ("How you work", r"^1\. ", "a numbered list, starting at 1.", "no_numbered_steps"),
        ("Definition of done", r"^- \[ \] ", "a checklist of - [ ] items.", "no_checklist"),
        ("Your team", r"\{\{ ?team ?\}\}", "{{ team }}, the list of the other agents.", "no_team"),
    )
    for name, pattern, wanted, code in rules:
        section = by_name.get(name)
        if section is not None and re.search(pattern, section.text, re.MULTILINE) is None:
            problems.append(at(section.line, code, f"{name} must hold {wanted}"))
    return problems
