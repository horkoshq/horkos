"""Making one edit on horkos.yaml in memory, through the document layer's functions.

SetValue adds the mappings above its key that are missing, but never a list item: an item is
added whole, by setting the index one past the end of its list. DeleteKey removes the mappings
above its key that it leaves empty, up to a list item, which stays; a key the file doesn't
have changes nothing. Every other failure raises the document layer's EditError.
"""

from typing import Any, cast

from horkos.config.document import (
    ConfigDocument,
    EditError,
    delete_key,
    get_value,
    move_key,
    rename_key,
    set_value,
)
from horkos.config.loader import KeyPath
from horkos.config.writer.edits import DeleteKey, MoveKey, Plain, RenameKey, SetValue

type YamlEdit = SetValue | DeleteKey | RenameKey | MoveKey
"""An edit of horkos.yaml, as opposed to a role file."""


def make_edit(document: ConfigDocument, edit: YamlEdit) -> bool:
    """Make `edit` on `document`. Returns False when it changes nothing."""
    match edit:
        case SetValue():
            return _set(document, edit.key, edit.value)
        case DeleteKey():
            if not has(document, edit.key):
                return False
            delete_key(document, edit.key)
            _remove_emptied(document, edit.key.parent)
        case RenameKey():
            rename_key(document, edit.key, edit.new_name)
        case MoveKey():  # pragma: no branch - the last kind of YamlEdit.
            move_key(document, edit.key, edit.new_parent, edit.position)
    return True


def has(document: ConfigDocument, path: KeyPath) -> bool:
    """Whether the file holds `path`."""
    try:
        get_value(document, path)
    except EditError:
        return False
    return True


def _remove_emptied(document: ConfigDocument, path: KeyPath) -> None:
    """Delete the mapping at `path`, and each above it, while a delete has left it empty."""
    while path.parts and isinstance(path.parts[-1], str):
        value = get_value(document, path)
        if not isinstance(value, dict) or value:
            return
        delete_key(document, path)
        path = path.parent


def _set(document: ConfigDocument, key: KeyPath, value: Plain) -> bool:
    parts = key.parts
    depth = next(
        (n for n in range(1, len(parts) + 1) if not has(document, KeyPath(parts[:n]))), None
    )
    if depth is None:  # The key is there: change its value, unless it already holds it.
        if _same(get_value(document, key), value):
            return False
        set_value(document, key, value)
        return True
    _refuse_new_items(document, key, depth)
    for part in reversed(parts[depth:]):
        value = {str(part): value}
    set_value(document, KeyPath(parts[:depth]), value)
    return True


def _refuse_new_items(document: ConfigDocument, key: KeyPath, depth: int) -> None:
    """Raise EditError when setting `key` needs a list item that isn't there, unless `key` is
    that item, one past the end of its list, and is set whole. `depth` counts the parts of `key`
    that are there, plus the first that isn't."""
    parts = key.parts
    for at in range(depth - 1, len(parts)):
        index = parts[at]
        if not isinstance(index, int):
            continue
        items = KeyPath(parts[:at])
        if at > depth - 1:  # The list itself is missing.
            raise EditError(
                f"{items} isn't in the file, so it has no item {index}. Set {items} to a whole "
                "list instead."
            )
        count = _length(get_value(document, items))
        if count is None or (index == count and at == len(parts) - 1):
            return  # Not a list, which the document layer words, or a whole new item.
        raise EditError(
            f"{items} has {count} item{'' if count == 1 else 's'}, so there's no {items}[{index}]."
            f" Add a new item whole, as one mapping set at {items}[{count}]."
        )


def _length(value: Any) -> int | None:
    return len(cast(list[Any], value)) if isinstance(value, list) else None


def _same(old: Any, new: Plain) -> bool:
    """Whether a single value already in the file is `new`: equal, and of the same kind, so
    true isn't 1 and 8800 isn't 8800.0 or "8800"."""
    kinds = (bool, int, float, str)
    if isinstance(old, dict | list) or isinstance(new, dict | list):
        return False
    return old == new and all(isinstance(old, kind) == isinstance(new, kind) for kind in kinds)
