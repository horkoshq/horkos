"""Finding a key path in a ConfigDocument, for the edits: where its value sits, and the column
its keys are written at."""

from dataclasses import dataclass
from typing import Any

from horkos.config.document.document import ConfigDocument
from horkos.config.document.gaps import Above, Node, is_list, is_mapping
from horkos.config.loader.sources import KeyPath


class EditError(ValueError):
    """An edit can't be made: the path is missing, or the new key is already there."""

    code = "config.cant-edit"


@dataclass(frozen=True)
class Place:
    """Where a key path's value sits: its container, its key there, and where that is."""

    container: Node
    key: Any
    above: Above

    @property
    def index(self) -> int:
        if is_mapping(self.container):
            return list(self.container).index(self.key)
        return int(self.key)


def find(document: ConfigDocument, path: KeyPath, *, missing_key: bool = False) -> Place:
    """The place of `path`. With `missing_key`, its last key may be missing from its mapping,
    or its last index may be one past the end of its list."""
    if not path.parts:
        raise EditError("An edit needs a key path, such as server.port.")
    container: Any = document.root
    above: Above = None
    *steps, last = path.parts
    for part in steps:
        if not holds(container, part):
            raise EditError(f"{file_name(document)} has no {path}.")
        above, container = (container, part), container[part]
    addable = missing_key and (
        (is_mapping(container) and isinstance(last, str))
        or (is_list(container) and last == len(container))
    )
    if not (holds(container, last) or addable):
        raise EditError(f"{file_name(document)} has no {path}.")
    return Place(container, last, above)


def holds(container: Node, part: str | int) -> bool:
    if is_mapping(container):
        return isinstance(part, str) and part in container
    if is_list(container):
        return isinstance(part, int) and 0 <= part < len(container)
    return False


def key_place(document: ConfigDocument, path: KeyPath, done: str) -> Place:
    place = find(document, path)
    if not is_mapping(place.container):
        raise EditError(f"{path} is an item of a list: only a key can be {done}.")
    return place


def keys_column(mapping: Node) -> int | None:
    """The column the keys of `mapping` are at, from any key read from the file: the keys of a
    block mapping share one. None when an edit made every key in it, or made the mapping."""
    lines = mapping.lc.data
    for key in list(mapping):
        if lines is not None and key in lines:
            return int(mapping.lc.key(key)[1])
    return None


def child_column(document: ConfigDocument, path: KeyPath) -> int | None:
    """The column the keys of the mapping at `path` go in, from where its own key is. A list
    item's keys start after its dash, at the list's sequence indent."""
    if not path.parts:
        return 0
    column = _column_of(document, path)
    if column is None or isinstance(path.parts[-1], int):
        return column
    return column + document.layout.mapping


def _column_of(document: ConfigDocument, path: KeyPath) -> int | None:
    """The column the item at `path` starts in: its key, or for a list item, its content."""
    place = find(document, path)
    if is_list(place.container):
        parent = _column_of(document, path.parent) if path.parent.parts else 0
        return None if parent is None else parent + document.layout.sequence
    column = keys_column(place.container)
    return column if column is not None else child_column(document, path.parent)


def file_name(document: ConfigDocument) -> str:
    return document.path.name
