"""Putting a value in a mapping or list: a new key, or a new value for one, with the comment
lines around it left where they belong. See gaps.py for where ruamel.yaml keeps them."""

from typing import Any, cast

from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.scalarstring import DoubleQuotedScalarString, SingleQuotedScalarString

from horkos.config.document.columns import set_column
from horkos.config.document.gaps import (
    Above,
    Comment,
    Gap,
    Node,
    gap_after,
    gap_before,
    is_block,
    is_list,
    is_mapping,
)
from horkos.config.loader.core_schema import resolve_plain


def insert(
    mapping: Node,
    index: int,
    key: str,
    value: Any,
    above: Above,
    *,
    lead: str = "",
    comments: list[Any] | None = None,
) -> None:
    """Put `key: value` at `index`. `lead` goes directly above it. The lines that were above
    the item now at `index + 1`, or above what follows the mapping, go below it.

    `comments` is the key's own entry of comments, when it comes from elsewhere in the file.
    """
    own, rest = gap_before(mapping, index, above).read()
    mapping.insert(index, key, value)
    if comments is not None:
        mapping.ca.items[key] = comments
    gap_before(mapping, index, above).write(own, lead)
    tail = gap_after(mapping, index)
    tail.write(tail.read()[0], rest)


def append(items: Node, value: Any, above: Above) -> None:
    """Add `value` at the end of the list `items`. The lines that were below its last item, down
    to what follows the list, go below the new one."""
    index = len(items)
    own, rest = gap_before(items, index, above).read()
    items.append(value)
    gap_before(items, index, above).write(own, "")
    tail = gap_after(items, index)
    tail.write(tail.read()[0], rest)


def replace(container: Node, index: int, value: Any) -> None:
    """Set the item at `index` to `value`. The comment at the end of the key's line and the
    lines below the old value stay. Comments inside the old value go with it."""
    key = list(container)[index] if is_mapping(container) else index
    old = container[key]
    if not is_block(old) and not is_block(value):
        container[key] = value  # Its token, the comment after it, stays with the key.
        _keep_distance(Gap(container, key).token(), _width(value) - _width(old))
        return
    _, after = gap_after(container, index).read()
    line = _line_comment(container, key, old)
    if is_block(old) != is_block(value):  # The line now ends after the value, or after the colon.
        width = 1 + _width(old if is_block(value) else value)
        _keep_distance(line, -width if is_block(value) else width)
    container[key] = value
    if is_mapping(container):
        container.ca.items.pop(key, None)
        if line is not None:
            container.ca.items[key] = [None, None, line, None]
    if is_block(value):
        value.ca.comment = [line, None] if line is not None else None
        tail = gap_after(container, index)
        tail.write(tail.read()[0], after)
    else:
        Gap(container, key).write(line.value if line is not None else "\n", after)


def _line_comment(container: Node, key: Any, old: Any) -> Comment | None:
    """The comment at the end of the key's line, alone, or None. Only a mapping's key has one."""
    if not is_mapping(container):
        return None
    if is_block(old):
        token = old.ca.comment[0] if old.ca.comment else None
    else:
        token = Gap(container, key).token()
    if token is None or not token.value.startswith("#"):
        return None
    token.value = token.value.partition("\n")[0] + "\n"
    return token


def _keep_distance(token: Comment | None, change: int) -> None:
    """Move a comment at the end of a line by `change`, the change in the line's length, so it
    stays as far from the value as it was."""
    if token is not None and token.value.startswith("#"):
        set_column(token, token.start_mark.column + change)


def _width(value: Any) -> int:
    """How many characters a single value takes on its line, near enough for a comment after it."""
    if value is None:  # Written as nothing, without the space before it.
        return -1
    if isinstance(value, bool):
        return len(str(value))
    written_quoted = isinstance(value, SingleQuotedScalarString | DoubleQuotedScalarString)
    # Plain text that would read as another type, such as 8800, is written in quotes.
    needs_quotes = isinstance(value, str) and not isinstance(resolve_plain(value), str)
    return len(str(value)) + (2 if written_quoted or needs_quotes else 0)


def editable(value: Any) -> Any:
    """`value` with every dict and list made into ruamel.yaml's, which can hold comments."""
    if is_mapping(value) or is_list(value):
        return value
    made: Any
    if isinstance(value, dict):
        made = CommentedMap()
        for key, each in cast(dict[Any, Any], value).items():
            made[key] = editable(each)
        return made
    if isinstance(value, list | tuple):
        made = CommentedSeq()
        made.extend(editable(each) for each in cast(list[Any], value))
        return made
    return value
