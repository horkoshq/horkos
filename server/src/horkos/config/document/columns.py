"""Comment columns: moving every comment of a value when its key goes to another depth, and
putting one comment at a column. ruamel.yaml writes a comment at the end of a line at its
token's column, and a comment line read from the file at that column too."""

from typing import Any

from ruamel.yaml.error import CommentMark
from ruamel.yaml.tokens import CommentToken

from horkos.config.document.gaps import Comment, Node, is_list, is_mapping, shift


def move_comments(value: object, entry: list[Any] | None, spaces: int) -> None:
    """Move every comment inside `value`, and in its key's `entry`, right by `spaces`, or left
    when it's negative, for a key moved to another depth."""
    for token, own in _comments_in(value, entry):
        if own and token.value.startswith("#"):  # A comment at the end of a line of YAML.
            set_column(token, token.start_mark.column + spaces)
        if own or not (token.start_mark.column and token.value.startswith("#")):
            token.value = shift(token.value, spaces, own=own)
        else:  # A comment line whose indent the token's column holds, as read.
            set_column(token, token.start_mark.column + spaces)


def set_column(token: Comment, column: int) -> None:
    """Put the comment at `column`. Its mark may be shared, so it gets a new one."""
    token.start_mark = CommentMark(max(column, 0))


def _comments_in(value: Node, entry: list[Any] | None) -> list[tuple[Comment, bool]]:
    """Every comment token in `value` and `entry`, each once though ruamel.yaml shares some,
    and whether its first line ends a line of YAML, as shift's `own` says."""
    held: list[tuple[Any, bool]] = []
    if entry is not None:
        before: list[Comment] = entry[3] or []
        held += [(entry[2], True), *((each, False) for each in before)]
    pending: list[Node] = [value]
    while pending:
        node: Node = pending.pop()
        if not (is_mapping(node) or is_list(node)):
            continue
        line, lines = (node.ca.comment or [None, None])[:2]
        starting: list[Comment] = lines or []
        held += [(line, True), *((each, False) for each in starting)]
        entries: list[list[Any]] = list(node.ca.items.values())
        for item in entries:
            held.append((item[2] if is_mapping(node) else item[0], True))
            if is_mapping(node):
                above_key: list[Comment] = item[3] or []
                held.extend((each, False) for each in above_key)
        pending.extend(node.values() if is_mapping(node) else node)
    found: dict[int, tuple[Comment, bool]] = {}
    for token, own in held:
        if isinstance(token, CommentToken):
            found.setdefault(id(token), (token, own))
    return list(found.values())
