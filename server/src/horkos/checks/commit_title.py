"""Check a commit header or pull request title against the commit rules in `.horkos/commits.toml`.

The header follows Conventional Commits 1.0.0: `<type>[(<scope>)][!]: <description>`. Each rule
that fails gives one `Problem`, and the verdict carries a corrected example built from the title
where one can be: the type and scope in lowercase, an unknown scope dropped, the first letter of
the description lowercased and a trailing full stop removed. Placeholders such as `<type>` stand in
for what can't be guessed.

The title is cleaned of control characters before it is checked, so what is checked, printed and
suggested is what a reader sees.
"""

import re
from dataclasses import dataclass
from enum import StrEnum

from horkos.checks.commit_rules import CommitRules
from horkos.output import clean

# A word that may be a type, then an optional scope in parentheses, `!`, and the `:` with the
# spaces after it. Every part but the word is optional here, so each can be reported on its own.
_PREFIX = re.compile(
    r"(?P<type>[A-Za-z][\w-]*)(?:\((?P<scope>[^()]*)\))?(?P<bang>!)?(?P<colon>:)?(?P<space>\s*)"
)
# The line `git commit --verbose` adds: git drops it and everything below it.
_SCISSORS = re.compile(r"^\S+ -+ >8 -+$")

TYPE_PLACEHOLDER = "<type>"
SCOPE_PLACEHOLDER = "<scope>"
DESCRIPTION_PLACEHOLDER = "<description>"


class TitleKind(StrEnum):
    """What the title is: a pull request title, or the header of a local commit message."""

    PR = "pr"
    COMMIT = "commit"


@dataclass(frozen=True, slots=True)
class Problem:
    """One rule the title breaks: which one, and exactly what is wrong."""

    rule: str
    message: str


@dataclass(frozen=True, slots=True)
class Verdict:
    """What the check found. `fixed` is the corrected example, set only when there are problems."""

    title: str
    problems: tuple[Problem, ...] = ()
    exempt: bool = False
    fixed: str = ""

    @property
    def ok(self) -> bool:
        return not self.problems


@dataclass(frozen=True, slots=True)
class _Header:
    """The parts of a header. `type` is None when the title doesn't start with a type."""

    type: str | None
    scope: str | None
    bang: bool
    separator: Problem | None
    description: str


def _parse(title: str, types: list[str]) -> _Header:
    match = _PREFIX.match(title)
    # Without a colon, only a known type, a scope or a "!" shows that the title has a prefix that
    # lacks just the ": ". Otherwise the title is all description, such as "Add thing".
    if match is None or not (
        match["colon"]
        or match["type"].lower() in types
        or match["scope"] is not None
        or match["bang"]
    ):
        missing = f'missing "<type>: " at the start; allowed types: {", ".join(types)}'
        return _Header(None, None, False, Problem("separator", missing), title)
    word, scope, bang, colon, space = match.group("type", "scope", "bang", "colon", "space")
    rest = title[match.end() :]
    prefix = title[: match.start("colon") if colon else match.start("space")]
    separator = None
    if not colon:
        separator = f'missing ": " after "{prefix}"'
    elif rest and not space:
        separator = f'missing the space in ": " after "{prefix}"'
    elif rest and space != " ":
        separator = f'use exactly one space in ": " after "{prefix}"'
    problem = Problem("separator", separator) if separator else None
    return _Header(word, scope, bool(bang), problem, rest)


def _type_problem(header: _Header, rules: CommitRules) -> Problem | None:
    types = list(rules.types)
    if header.type is None or header.type in rules.types:
        return None
    hint = " (types are lowercase)" if header.type.lower() in rules.types else ""
    return Problem("type", f'unknown type "{header.type}"{hint}; allowed: {", ".join(types)}')


def _scope_problem(header: _Header, rules: CommitRules) -> Problem | None:
    allowed = f"allowed: {', '.join(rules.scopes)}"
    if header.type is None:
        return None
    if header.scope is None:
        return Problem("scope", f"missing scope; {allowed}") if rules.require_scope else None
    if header.scope in rules.scopes:
        return None
    if not header.scope:
        return Problem("scope", f'empty scope "()"; {allowed}')
    hint = " (scopes are lowercase)" if header.scope.lower() in rules.scopes else ""
    return Problem("scope", f'unknown scope "{header.scope}"{hint}; {allowed}')


def _description_problems(description: str, rules: CommitRules) -> list[Problem]:
    if not description:
        return [Problem("description", 'empty description after ": "')]
    problems: list[Problem] = []
    if rules.lowercase_start and description[0].isupper():
        problems.append(
            Problem(
                "lowercase",
                f'the description starts with a capital "{description[0]}"; start it in lowercase',
            )
        )
    if rules.no_trailing_period and description.endswith("."):
        problems.append(Problem("period", "the description ends with a full stop; remove it"))
    return problems


def _fixed_type(header: _Header, rules: CommitRules) -> str:
    if header.type is not None and header.type.lower() in rules.types:
        return header.type.lower()
    return TYPE_PLACEHOLDER


def _fixed_scope(header: _Header, rules: CommitRules) -> str:
    scope = header.scope
    if scope is not None and scope.lower() in rules.scopes:
        return f"({scope.lower()})"
    # An unknown scope is dropped when a scope is optional, since that is always valid.
    return f"({SCOPE_PLACEHOLDER})" if rules.require_scope else ""


def _fixed_description(description: str, rules: CommitRules) -> str:
    if rules.no_trailing_period:
        description = description.rstrip(".").rstrip()
    if rules.lowercase_start and description[:1].isupper():
        description = description[0].lower() + description[1:]
    return description or DESCRIPTION_PLACEHOLDER


def _fixed(header: _Header, rules: CommitRules) -> str:
    bang = "!" if header.bang and rules.allow_bang else ""
    return (
        f"{_fixed_type(header, rules)}{_fixed_scope(header, rules)}{bang}: "
        f"{_fixed_description(header.description.strip(), rules)}"
    )


def check_title(raw: str, rules: CommitRules, kind: TitleKind) -> Verdict:
    """Check `raw`, a pull request title or a commit header, against `rules`."""
    title = clean(raw).strip()
    if kind is TitleKind.COMMIT and any(p.search(title) for p in rules.exempt_commit_patterns):
        return Verdict(title, exempt=True)
    header = _parse(title, list(rules.types))
    found = [_type_problem(header, rules), _scope_problem(header, rules), header.separator]
    if header.bang and not rules.allow_bang:
        found.append(
            Problem(
                "breaking", 'a "!" is not allowed; mark the change with a BREAKING CHANGE: footer'
            )
        )
    problems = [problem for problem in found if problem is not None]
    description = _description_problems(header.description.strip(), rules)
    # The order CONTRIBUTING.md describes: the prefix, an empty description, the length, then the
    # description's first letter and last character.
    problems += [p for p in description if p.rule == "description"]
    if len(title) > rules.max_length:
        problems.append(
            Problem(
                "length",
                f"the header is {len(title)} characters; the limit is {rules.max_length}",
            )
        )
    problems += [p for p in description if p.rule != "description"]
    if not problems:
        return Verdict(title)
    return Verdict(title, tuple(problems), fixed=_fixed(header, rules))


def first_line(text: str) -> str:
    """Return the first line of `text` that isn't blank, without surrounding spaces."""
    return next((line.strip() for line in text.splitlines() if line.strip()), "")


def message_subject(text: str, comment_char: str = "#") -> str:
    """Return the header of a commit message file as git will record it.

    Git drops the scissors line that `git commit --verbose` adds and everything below it, then the
    lines that start with the comment character, before it records the message.
    """
    kept: list[str] = []
    for line in text.splitlines():
        if _SCISSORS.match(line):
            break
        if not line.startswith(comment_char):
            kept.append(line)
    return first_line("\n".join(kept))
