"""The text between two items of a mapping or list: line ends, blank lines and comments.

ruamel.yaml keeps what follows an item on that item's last value: the comment at the end of its
line, then every blank and comment line down to the next item. So the comment above a key is
held by whatever comes before it: the previous item's last value, or the start of the mapping.
A Gap reads and writes that text wherever it's held, so edits.py can carry a key's comments
with it and leave the others where they are.

A gap has two parts. `own` ends the line before it: that line's comment and its line break, or
nothing at the very start of a mapping. `rest` is every line after, down to the next item. The
comment lines at the end of `rest`, with no blank line between them and the item, are the
item's lead: they belong to it.
"""

from typing import Any

from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.error import CommentMark
from ruamel.yaml.tokens import CommentToken

type Node = Any
"""A CommentedMap or a CommentedSeq. ruamel.yaml leaves the attributes that hold comments (ca),
positions (lc) and style (fa) untyped, so nodes are handled as Any, and is_mapping and is_list
say which they are."""
type Above = tuple[Node, Any] | None
"""Where a container sits: its parent and its key there, or None for the top of the file."""
type Comment = Any
"""A ruamel.yaml CommentToken: its text is `value`, its column `start_mark.column`."""


def split_lead(rest: str) -> tuple[str, str]:
    """`rest` as the lines that stay and the lead: the comment lines directly above the item."""
    lines = rest.splitlines(keepends=True)
    start = len(lines)
    while start and lines[start - 1].lstrip(" ").startswith("#"):
        start -= 1
    return "".join(lines[:start]), "".join(lines[start:])


def shift(text: str, spaces: int, *, own: bool = False) -> str:
    """`text` with each comment line moved right by `spaces`, or left when it's negative. With
    `own`, its first line ends the line before, and stays as it is."""
    first, rest = text.partition("\n")[0] + "\n", text.partition("\n")[2]
    lines = (rest if own else text).splitlines(keepends=True)
    for index, line in enumerate(lines):
        stripped = line.lstrip(" ")
        if stripped.startswith("#"):
            width = max(len(line) - len(stripped) + spaces, 0)
            lines[index] = " " * width + stripped
    return (first if own else "") + "".join(lines)


def is_mapping(value: object) -> bool:
    return isinstance(value, CommentedMap)


def is_list(value: object) -> bool:
    return isinstance(value, CommentedSeq)


def is_block(value: object) -> bool:
    """Whether `value` is a mapping or list written in block style, with at least one item."""
    return (is_mapping(value) or is_list(value)) and bool(value) and not _flow(value)


def key_at(container: Node, index: int) -> Any:
    return list(container)[index] if is_mapping(container) else index


def new_token(text: str, column: int = 0) -> Comment:
    return CommentToken(text, CommentMark(column), None)


class Gap:
    """The text after one item: held on its last value's token. With no token, it's a bare
    line break."""

    def __init__(self, container: Node, key: Any) -> None:
        self.container = container
        self.key = key
        self.slot = 2 if is_mapping(container) else 0

    def token(self) -> Comment | None:
        entry = self.container.ca.items.get(self.key)
        return entry[self.slot] if entry else None

    def read(self) -> tuple[str, str]:
        token = self.token()
        text: str = token.value if token is not None else "\n"
        own, _, rest = text.partition("\n")
        return own + "\n", rest

    def write(self, own: str, rest: str) -> None:
        token = self.token()
        if token is not None:
            token.value = own + rest
        elif own + rest != "\n":
            size = 4 if is_mapping(self.container) else 2
            entry = self.container.ca.items.setdefault(self.key, [None] * size)
            entry[self.slot] = new_token(own + rest)
        elif self.key in self.container.ca.items:
            self.container.ca.items[self.key][self.slot] = None


class StartGap:
    """The text at the start of a mapping or list, before its first item: the comment at the
    end of its parent key's line, then the lines below it."""

    def __init__(self, container: Node, above: Above) -> None:
        self.container = container
        self.above = above

    def _comment(self) -> list[Any]:
        if self.container.ca.comment is None:
            self.container.ca.comment = [None, None]
        return self.container.ca.comment

    def read(self) -> tuple[str, str]:
        line, lines = self._comment()[:2]
        tokens: list[Comment] = lines or []
        text = "".join(_indented(token) for token in tokens)
        if line is None:
            return "", text
        own, _, rest = line.value.partition("\n")
        return own + "\n", rest + text

    def write(self, own: str, rest: str) -> None:
        comment = self._comment()
        if comment[0] is not None:
            comment[0].value = own + rest
            lines: list[Comment] | None = None
        else:
            lines = [new_token(rest)] if rest else None
        comment[1] = lines
        if self.above is not None:  # The parent keeps the same lines for its key: keep them equal.
            parent, key = self.above
            entry = parent.ca.items.get(key)
            if entry is not None and is_mapping(parent):
                entry[3] = lines


def gap_before(container: Node, index: int, above: Above) -> Gap | StartGap:
    """The gap before the item at `index`: the start's, or the one after the item before it."""
    return StartGap(container, above) if index == 0 else gap_after(container, index - 1)


def gap_after(container: Node, index: int) -> Gap:
    """The gap after the item at `index`, held by its last value, however deep."""
    key = key_at(container, index)
    value = container[key]
    if is_block(value):
        return gap_after(value, len(value) - 1)
    return Gap(container, key)


def _indented(token: Comment) -> str:
    """A comment line as the file holds it: ruamel.yaml keeps its indent as the column."""
    text: str = token.value
    indent: int = token.start_mark.column if text.startswith("#") else 0
    return " " * indent + text


def _flow(value: Node) -> bool:
    return bool(value.fa.flow_style())
