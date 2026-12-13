"""ErrorCode: one entry of the error catalogue, the page a code leads to.

An error code answers "have I seen this before, and what do people do about it?". It's printed
with the error (`code: state.locked · id: 7f3a2c1b`), kept in the log record, and leads to one
section of docs/reference/errors.md that says what it means, why it happens and how to fix it.
"""

import re
from dataclasses import dataclass
from typing import Literal

DOCS = "https://horkoshq.github.io/horkos/reference/errors/"
"""The errors page on the docs site. Each code's section is at its anchor."""
REPORT = "https://github.com/horkoshq/horkos/issues/new?template=bug_report.yml"
"""Where a Horkos bug is reported: the bug report form."""
CODE_SHAPE = re.compile(r"[a-z]+\.[a-z0-9]+(?:-[a-z0-9]+)*")
"""`area.short-name`: a lowercase area, a dot, then words joined by hyphens."""

type Owner = Literal["user", "bug"]


@dataclass(frozen=True, slots=True)
class ErrorCode:
    """What a code means, why it happens and what fixes it. Answers "what do I do now?"."""

    code: str
    """Stable, as `area.short-name`. Never renamed or reused for another meaning."""
    title: str
    """The error in a few words, as a heading."""
    meaning: str
    """What happened, in one or two plain sentences."""
    causes: tuple[str, ...]
    """The common reasons it happens, most likely first."""
    fixes: tuple[str, ...]
    """What the user can do, first thing first."""
    owner: Owner = "user"
    """"user" when it's the user's to fix; "bug" when it's a Horkos bug, to report."""
    reserved_for: str = ""
    """The unit that will raise it, for a code no code raises yet, such as "P1.11-5"."""

    def __post_init__(self) -> None:
        if CODE_SHAPE.fullmatch(self.code) is None:
            raise ValueError(f"{self.code!r} isn't area.short-name.")
        if not (self.title and self.meaning and self.causes and self.fixes):
            raise ValueError(f"{self.code} needs a title, a meaning, causes and fixes.")

    @property
    def area(self) -> str:
        """The part before the dot, such as `state`."""
        return self.code.split(".", 1)[0]

    @property
    def anchor(self) -> str:
        """The section's anchor on the errors page: the code with hyphens for dots."""
        return self.code.replace(".", "-")

    @property
    def docs(self) -> str:
        """The link to this code's section."""
        return f"{DOCS}#{self.anchor}"


def entry(
    code: str,
    title: str,
    meaning: str,
    causes: tuple[str, ...],
    fixes: tuple[str, ...],
    owner: Owner = "user",
    reserved_for: str = "",
) -> tuple[str, ErrorCode]:
    """One catalogue entry, keyed by its code."""
    return code, ErrorCode(code, title, meaning, causes, fixes, owner, reserved_for)
