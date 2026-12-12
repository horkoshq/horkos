"""Words the YAML parser's errors for people: what's wrong on the line, and what to do."""

from pathlib import PurePath
from typing import Any, NamedTuple

from horkos.config.loader.errors import ConfigProblem
from horkos.config.loader.sources import Source


class _Wording(NamedTuple):
    problem: str
    """How the parser's reason starts."""
    context: str
    """Text the parser's context must hold, or empty for any."""
    message: str
    fix: str
    at_context: bool
    """Point at where the parser's context starts, such as an opening quote, not where it
    noticed the problem."""


_WORDINGS = (
    _Wording(
        "mapping values are not allowed here",
        "",
        "A value can't hold another key on the same line.",
        "If the value holds ': ', put it in quotes, such as name: 'Acme: west'. "
        "Otherwise, move the key to its own line.",
        False,
    ),
    _Wording(
        "found character '\\t'",
        "",
        "A tab indents this line, and YAML indents with spaces only.",
        "Replace the tab with spaces.",
        False,
    ),
    _Wording(
        "found unexpected end of stream",
        "quoted",
        "A quote opened here is never closed.",
        "Add the closing quote.",
        True,
    ),
    _Wording(
        "could not find expected ':'",
        "",
        "This line has no colon, so it's neither a key nor a list item.",
        "Add a colon after the key, such as name: Acme.",
        True,
    ),
    _Wording(
        "expected <block end>",
        "",
        "This line is indented differently from the lines around it.",
        "Line it up with the other keys at its level, using spaces.",
        False,
    ),
    _Wording(
        "expected ',' or ']'",
        "",
        "A list opened with [ here isn't closed.",
        "Add ] after its last item, with a comma between items.",
        True,
    ),
    _Wording(
        "expected ',' or '}'",
        "",
        "A mapping opened with { here isn't closed.",
        "Add } after its last key, with a comma between keys.",
        True,
    ),
    _Wording(
        "expected the node content, but found '<stream end>'",
        "",
        "The file ends inside a list opened with [ or a mapping opened with {.",
        "Close it with ] or }.",
        False,
    ),
    _Wording(
        "found unknown escape character",
        "",
        "This double-quoted value has a backslash before a character that isn't an escape.",
        "Write \\\\ for a backslash, or use single quotes, which have no escapes.",
        False,
    ),
    _Wording(
        "sequence entries are not allowed here",
        "",
        "A list item can't start on the same line as its key.",
        "Move the - to the next line, indented under the key.",
        False,
    ),
)


def syntax_problem(error: Any, file: PurePath) -> ConfigProblem:
    """One problem for ruamel.yaml's MarkedYAMLError, at its line and column, in plain words."""
    reason = str(error.problem or error.context)
    context = str(error.context or "")
    for wording in _WORDINGS:
        if reason.startswith(wording.problem) and wording.context in context:
            mark = error.context_mark if wording.at_context else error.problem_mark
            return _problem(mark or error.problem_mark, file, wording.message, wording.fix)
    message = f"YAML can't read this line: {reason}."
    fix = "Check the quotes, colons and indentation here and on the line above."
    return _problem(error.problem_mark or error.context_mark, file, message, fix)


def _problem(mark: object, file: PurePath, message: str, fix: str) -> ConfigProblem:
    line = getattr(mark, "line", 0) + 1
    column = getattr(mark, "column", 0) + 1
    return ConfigProblem(None, Source.file(file, line, column), message, fix, "yaml_syntax")


def character_problem(error: Any, text: str, file: PurePath) -> ConfigProblem:
    """One problem for ruamel.yaml's ReaderError: a character YAML doesn't allow, such as a
    control character."""
    index = int(error.position)
    line = text.count("\n", 0, index) + 1
    column = index - (text.rfind("\n", 0, index) + 1) + 1
    message = (
        f"This line holds the character U+{int(error.character):04X}, which YAML doesn't allow."
    )
    fix = "Remove it. Inside double quotes, write it as an escape, such as \\t for a tab."
    return ConfigProblem(None, Source.file(file, line, column), message, fix, "yaml_character")
