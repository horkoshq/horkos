"""The edits a ConfigDocument takes, each by KeyPath, each keeping comments where they belong.

A key's comments are the one at the end of its line, those inside its value, and its lead: the
comment lines directly above it, with no blank line between. They stay with the key through a
rename, go with it in a move, and go away with it in a delete. Every other comment, and every
blank line, stays where it was. A missing path or a clash raises EditError.
"""

from dataclasses import dataclass
from typing import Any

from ruamel.yaml.scalarstring import ScalarString

from horkos.config.document.columns import move_comments, set_column
from horkos.config.document.document import ConfigDocument
from horkos.config.document.gaps import (
    Gap,
    Node,
    StartGap,
    gap_after,
    gap_before,
    is_list,
    is_mapping,
    shift,
    split_lead,
)
from horkos.config.document.places import (
    EditError,
    Place,
    child_column,
    file_name,
    find,
    key_place,
    keys_column,
)
from horkos.config.document.placing import append, editable, insert, replace
from horkos.config.loader.sources import KeyPath


def get_value(document: ConfigDocument, path: KeyPath) -> Any:
    """The value at `path`, as ruamel.yaml holds it: mappings are dicts and lists are lists."""
    place = find(document, path)
    return place.container[place.key]


def set_value(document: ConfigDocument, path: KeyPath, value: Any) -> None:
    """Set `path` to `value`, keeping the key's comments. A key that's missing is added at the
    end of its mapping, which must exist, and an index one past the end of a list adds an item
    there. Text keeps the quotes it was written with."""
    place = find(document, path, missing_key=True)
    if is_mapping(place.container) and place.key not in place.container:
        insert(place.container, len(place.container), place.key, editable(value), place.above)
        return
    if is_list(place.container) and place.key == len(place.container):
        append(place.container, editable(value), place.above)
        return
    old = place.container[place.key]
    if isinstance(old, ScalarString) and isinstance(value, str):
        value = type(old)(value)
    replace(place.container, place.index, editable(value))


def rename_key(document: ConfigDocument, path: KeyPath, name: str) -> None:
    """Rename the key at `path` to `name`, in its place, with its value and comments."""
    place = key_place(document, path, "renamed")
    mapping = place.container
    if name in mapping:
        raise EditError(f"{file_name(document)} already has {path.parent.child(name)}.")
    index, value = place.index, mapping[place.key]
    comments = mapping.ca.items.pop(place.key, None)
    lines = mapping.lc.data  # None in a mapping an edit made: it has no lines yet.
    line = lines.pop(place.key, None) if lines is not None else None
    del mapping[place.key]
    mapping.insert(index, name, value)
    if comments is not None:
        mapping.ca.items[name] = comments
        line_end = comments[2]
        if line_end is not None and line_end.value.startswith("#"):  # Keep its distance.
            set_column(line_end, line_end.start_mark.column + len(name) - len(str(place.key)))
    if lines is not None and line is not None:
        lines[name] = line


def move_key(
    document: ConfigDocument, path: KeyPath, to: KeyPath, position: int | None = None
) -> None:
    """Move the key at `path` into the mapping at `to`, with its value and its comments. It goes
    at the end of that mapping, or at `position` there, counted after it has left."""
    place = key_place(document, path, "moved")
    if to.is_within(path):
        raise EditError(f"{path} can't move into itself.")
    target = find(document, to) if to.parts else None
    mapping = target.container[target.key] if target is not None else document.root
    if not is_mapping(mapping):
        raise EditError(f"{to} isn't a section, so it can't hold {place.key}.")
    if place.key in mapping and mapping is not place.container:
        raise EditError(f"{file_name(document)} already has {to.child(place.key)}.")
    room = len(mapping) - (mapping is place.container)
    if position is not None and not 0 <= position <= room:
        where = to if to.parts else "the top of the file"
        raise EditError(f"{place.key} can go at 0 to {room} in {where}, not {position}.")
    column = keys_column(place.container)
    taken = _detach(place)
    to_column = keys_column(mapping)
    if to_column is None:  # A mapping made by an edit: its keys go one indent under it.
        to_column = child_column(document, to)
    spaces = to_column - column if to_column is not None and column is not None else 0
    move_comments(taken.value, taken.comments, spaces)
    above = (target.container, target.key) if target is not None else None
    at = len(mapping) if position is None else position
    lead = shift(taken.lead, spaces)
    insert(mapping, at, place.key, taken.value, above, lead=lead, comments=taken.comments)


def delete_key(document: ConfigDocument, path: KeyPath) -> None:
    """Delete the key or list item at `path`, with its value and its own comments."""
    _detach(find(document, path))


@dataclass(frozen=True)
class _Detached:
    """An item taken out of the file: its value, its lead, and its key's own comments."""

    value: Any
    lead: str
    comments: list[Any] | None


def _detach(place: Place) -> _Detached:
    """Take the item at `place` out. The lines below it, above the next item, take its place."""
    container, index = place.container, place.index
    own, rest = gap_before(container, index, place.above).read()
    kept, lead = split_lead(rest)
    _, after = gap_after(container, index).read()
    value = container[place.key]
    if is_mapping(container):
        comments = container.ca.items.pop(place.key, None)
        del container[place.key]
    else:  # ruamel.yaml drops the item's comments and moves those of the later items up.
        comments = None
        del container[index]
    gap_before(container, index, place.above).write(own, kept + after)
    if not container and place.above is not None:
        _close(container, place.above)
    return _Detached(value, lead, comments)


def _close(container: Node, above: tuple[Node, Any]) -> None:
    """An emptied mapping or list is written as {} or [] on its key's line, so the lines its
    start held go after it there, after the comment at the end of that line, if it has one."""
    container.fa.set_flow_style()
    own, rest = StartGap(container, above).read()
    if own:  # The key shares this comment: it ends the line, as far from {} as from the colon.
        line = container.ca.comment[0]
        set_column(line, line.start_mark.column + len(" {}"))
        return
    container.ca.comment = None
    parent, key = above
    entry = parent.ca.items.get(key)
    if entry is not None and is_mapping(parent):
        entry[3] = None
    Gap(parent, key).write("\n", rest)
