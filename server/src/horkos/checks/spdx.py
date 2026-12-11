"""Parse and evaluate SPDX licence expressions, such as `(MIT OR Apache-2.0) AND Unicode-3.0`.

The grammar is the one in the SPDX specification, annex D:

- An identifier is a run of letters, digits, `.`, `-`, `+` and `:`, such as `MIT`, `GPL-2.0+` or
  `LicenseRef-custom`. Identifiers compare without regard to case.
- `WITH` binds tightest and names a licence exception: `Apache-2.0 WITH LLVM-exception`.
- `AND` binds tighter than `OR`. Parentheses group.
- `/` is read as `OR`: Cargo and old npm packages wrote `MIT/Apache-2.0`, and crates.io reads it so.
- Operators are matched without regard to case, so `MIT or Apache-2.0` parses too.

An expression is allowed when `OR` has any allowed branch and `AND` has every part allowed. A
licence exception only adds permissions to the licence it modifies, so `X WITH E` is judged by
`X`. Aliases map free-text licence strings to SPDX expressions, before parsing (the whole string)
and after it (each identifier).
"""

import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass

_TOKEN = re.compile(r"\s*(?:(?P<paren>[()])|(?P<slash>/)|(?P<word>[A-Za-z0-9.+:-]+))")
_OPERATORS = {"and": "AND", "or": "OR", "with": "WITH"}


class SpdxError(ValueError):
    """The text is not a valid SPDX licence expression."""


@dataclass(frozen=True, slots=True)
class License:
    """One licence identifier, with the licence exception that modifies it, if any."""

    id: str
    exception: str | None = None


@dataclass(frozen=True, slots=True)
class And:
    """Every part applies: the package is under all of them."""

    parts: tuple["Node", ...]


@dataclass(frozen=True, slots=True)
class Or:
    """Any branch applies: the user may choose one."""

    parts: tuple["Node", ...]


type Node = License | And | Or


def _tokens(text: str) -> Iterator[str]:
    position = 0
    stripped = text.rstrip()
    while position < len(stripped):
        match = _TOKEN.match(stripped, position)
        if match is None:
            raise SpdxError(f"unexpected character {stripped[position:].lstrip()[0]!r}")
        position = match.end()
        if match["paren"]:
            yield match["paren"]
        elif match["slash"]:
            yield "OR"
        else:
            word = match["word"]
            yield _OPERATORS.get(word.lower(), word)


class _Parser:
    def __init__(self, text: str) -> None:
        self.tokens = list(_tokens(text))
        self.index = 0

    def peek(self) -> str | None:
        return self.tokens[self.index] if self.index < len(self.tokens) else None

    def take(self) -> str:
        token = self.peek()
        if token is None:
            raise SpdxError("the expression ends too early")
        self.index += 1
        return token

    def identifier(self) -> str:
        token = self.take()
        if token in ("(", ")", "AND", "OR", "WITH"):
            raise SpdxError(f"expected a licence identifier, found {token!r}")
        return token

    def expression(self) -> Node:
        parts = [self.conjunction()]
        while self.peek() == "OR":
            self.take()
            parts.append(self.conjunction())
        return parts[0] if len(parts) == 1 else Or(tuple(parts))

    def conjunction(self) -> Node:
        parts = [self.term()]
        while self.peek() == "AND":
            self.take()
            parts.append(self.term())
        return parts[0] if len(parts) == 1 else And(tuple(parts))

    def term(self) -> Node:
        if self.peek() == "(":
            self.take()
            node = self.expression()
            if self.take() != ")":
                raise SpdxError("expected ')'")
            return node
        identifier = self.identifier()
        if self.peek() == "WITH":
            self.take()
            return License(identifier, self.identifier())
        return License(identifier)


def parse(text: str) -> Node:
    """Parse an SPDX expression. Raises `SpdxError` if it is empty or malformed."""
    parser = _Parser(text)
    if parser.peek() is None:
        raise SpdxError("the expression is empty")
    node = parser.expression()
    if parser.peek() is not None:
        raise SpdxError(f"unexpected {parser.peek()!r} after the expression")
    return node


def is_identifier(text: str) -> bool:
    """Return whether `text` is one licence identifier with no operator or exception."""
    try:
        node = parse(text)
    except SpdxError:
        return False
    return isinstance(node, License) and node.exception is None


def _lookup(aliases: Mapping[str, str], text: str) -> str | None:
    return aliases.get(text.strip())


def _expand(node: Node, aliases: Mapping[str, str], depth: int) -> Node:
    match node:
        case License(identifier, exception):
            target = _lookup(aliases, identifier)
            if target is None or depth > 0:
                return node
            expanded = _expand(parse(target), aliases, depth + 1)
            if exception is None:
                return expanded
            if isinstance(expanded, License) and expanded.exception is None:
                return License(expanded.id, exception)
            raise SpdxError(f"the alias of {identifier!r} cannot take an exception")
        case And(parts):
            return And(tuple(_expand(part, aliases, depth) for part in parts))
        case Or(parts):
            return Or(tuple(_expand(part, aliases, depth) for part in parts))


def resolve(text: str, aliases: Mapping[str, str]) -> Node:
    """Parse `text`, first replacing the whole string, then each identifier, by its alias.

    An alias is applied once and never to its own result. Raises `SpdxError` if neither the alias
    nor the text is a valid expression.
    """
    whole = _lookup(aliases, text)
    return _expand(parse(whole if whole is not None else text), aliases, 1 if whole else 0)


def is_allowed(node: Node, allowed: Callable[[str], bool]) -> bool:
    """Return whether the expression is allowed when `allowed` says which identifiers are."""
    match node:
        case License(identifier):
            return allowed(identifier)
        case And(parts):
            return all(is_allowed(part, allowed) for part in parts)
        case Or(parts):
            return any(is_allowed(part, allowed) for part in parts)


def identifiers(node: Node) -> list[str]:
    """Return the licence identifiers in the expression, in order, each once."""
    match node:
        case License(identifier):
            return [identifier]
        case And(parts) | Or(parts):
            found = [identifier for part in parts for identifier in identifiers(part)]
            return list(dict.fromkeys(found))
