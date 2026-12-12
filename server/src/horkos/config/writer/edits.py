"""The edits a config change is made of: frozen data, checked when made, with a JSON form.

SetValue, DeleteKey, RenameKey and MoveKey change horkos.yaml by KeyPath; WriteRoleFile writes
one role file. A change is an ordered tuple of them. to_json() and edit_from_json() carry them
to and from the API and the ledger. An edit that can never be made raises EditError when it's
made, before any file is read.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar, Self, cast

from pydantic import TypeAdapter, ValidationError

from horkos.config.document import EditError
from horkos.config.loader import FILE_ONLY, KeyPath
from horkos.config.sections.agents import RoleFile

type Plain = str | int | float | bool | Sequence[Plain] | Mapping[str, Plain] | None
"""A value SetValue can hold: what JSON and horkos.yaml can both write."""

MAX_ROLE_FILE_BYTES = 256 * 1024
"""The largest role file the writer writes: 256 KiB of UTF-8."""

_ROLE_FILE: TypeAdapter[str] = TypeAdapter(RoleFile)
_NO_PATH = "A role file needs a path, such as roles/reviewer.md."


@dataclass(frozen=True)
class SetValue:
    """Set the value at `key`, adding the mappings above it that are missing."""

    kind: ClassVar[str] = "set_value"
    key: KeyPath
    value: Plain

    def __post_init__(self) -> None:
        _check_key(self.key)
        object.__setattr__(self, "value", _plain(self.value, self.key))

    def to_json(self) -> dict[str, Any]:
        return {"kind": self.kind, "key": str(self.key), "value": self.value}

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Self:
        return cls(_key(data, "key"), cast(Plain, _field(data, "value", object)))


@dataclass(frozen=True)
class DeleteKey:
    """Delete the key or list item at `key`, and the mappings above it that it leaves empty, up
    to a list item. A key the file doesn't have is no change."""

    kind: ClassVar[str] = "delete_key"
    key: KeyPath

    def __post_init__(self) -> None:
        _check_key(self.key)

    def to_json(self) -> dict[str, Any]:
        return {"kind": self.kind, "key": str(self.key)}

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Self:
        return cls(_key(data, "key"))


@dataclass(frozen=True)
class RenameKey:
    """Rename the key at `key` to `new_name`, in its place."""

    kind: ClassVar[str] = "rename_key"
    key: KeyPath
    new_name: str

    def __post_init__(self) -> None:
        _check_key(self.key)
        if not self.new_name:
            raise EditError(f"Renaming {self.key} needs a new name.")
        _check_key(self.key.parent.child(self.new_name))

    def to_json(self) -> dict[str, Any]:
        return {"kind": self.kind, "key": str(self.key), "new_name": self.new_name}

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Self:
        return cls(_key(data, "key"), _field(data, "new_name", str))


@dataclass(frozen=True)
class MoveKey:
    """Move the key at `key` into the mapping at `new_parent`, at its end or at `position`."""

    kind: ClassVar[str] = "move_key"
    key: KeyPath
    new_parent: KeyPath
    position: int | None = None

    def __post_init__(self) -> None:
        _check_key(self.key)
        _check_key(self.new_parent.child(self.key.parts[-1]))
        if self.position is not None and (_not_int(self.position) or self.position < 0):
            raise EditError(f"Moving {self.key} needs a position of 0 or more, or none.")

    def to_json(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "key": str(self.key),
            "new_parent": str(self.new_parent),
            "position": self.position,
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Self:
        position = data.get("position")
        return cls(_key(data, "key"), _key(data, "new_parent"), position)


@dataclass(frozen=True)
class WriteRoleFile:
    """Write `text` to the role file at `path`, such as roles/reviewer.md, as UTF-8 with its
    line endings as given. A file that isn't there is made, with any folders it needs."""

    kind: ClassVar[str] = "write_role_file"
    path: str
    text: str

    def __post_init__(self) -> None:
        try:
            _ROLE_FILE.validate_python(self.path)
        except ValidationError as error:
            reason = error.errors()[0]["msg"] if self.path else _NO_PATH
            raise EditError(reason) from None
        try:
            size = len(self.text.encode("utf-8"))
        except UnicodeEncodeError:
            raise EditError(f"The text for {self.path} isn't valid UTF-8.") from None
        if size > MAX_ROLE_FILE_BYTES:
            kib = math.ceil(size / 1024)
            what = f"The text for {self.path} is {kib} KiB. A role file holds 256 KiB at most."
            raise EditError(what)

    def to_json(self) -> dict[str, Any]:
        return {"kind": self.kind, "path": self.path, "text": self.text}

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Self:
        return cls(_field(data, "path", str), _field(data, "text", str))


type Edit = SetValue | DeleteKey | RenameKey | MoveKey | WriteRoleFile
"""One edit of a change."""

EDITS: Mapping[str, type[Edit]] = {
    kind.kind: kind for kind in (SetValue, DeleteKey, RenameKey, MoveKey, WriteRoleFile)
}
"""Each kind of edit by the name its JSON form gives as `kind`."""


def edit_from_json(data: object) -> Edit:
    """The edit a to_json() document describes. Raises EditError for one that describes none."""
    if not isinstance(data, Mapping):
        raise EditError('An edit is a JSON object, such as {"kind": "delete_key", ...}.')
    fields = cast(Mapping[str, Any], data)
    kind = fields.get("kind")
    if not isinstance(kind, str) or kind not in EDITS:
        names = ", ".join(EDITS)
        raise EditError(f"An edit's kind is one of {names}, not {kind!r}.")
    return EDITS[kind].from_json(fields)


def _check_key(key: KeyPath) -> None:
    if not key.parts:
        raise EditError("An edit needs a key, such as server.port.")
    if any(key.is_within(only) for only in FILE_ONLY):
        raise EditError(f"{key} changes only through horkos config migrate.")


def _plain(value: object, key: KeyPath) -> Plain:
    """A copy of `value`, which must be plain data, so the edit can't change once it's made."""
    if value is None or isinstance(value, str | bool | int):
        return cast(Plain, value)
    if isinstance(value, float) and math.isfinite(value):
        return value
    if isinstance(value, list | tuple):
        return [_plain(each, key) for each in cast(list[object], value)]
    if isinstance(value, Mapping):
        items = cast(Mapping[object, object], value).items()
        if all(isinstance(name, str) for name, _ in items):
            return {cast(str, name): _plain(each, key) for name, each in items}
    shown = f"{value!r}" if isinstance(value, float) else type(cast(object, value)).__name__
    raise EditError(
        f"{key} can't be set to {shown}: a value is text, a number, true or false, null, "
        "or a list or mapping of those, with text keys."
    )


def _key(data: Mapping[str, Any], name: str) -> KeyPath:
    text = _field(data, name, str)
    try:
        return KeyPath.parse(text)
    except ValueError as error:
        raise EditError(f"{name}: {error}.") from None


def _field[T](data: Mapping[str, Any], name: str, kind: type[T]) -> T:
    if name not in data or not isinstance(data[name], kind):
        what = "text" if kind is str else "a value"
        raise EditError(f"This {data.get('kind')} edit needs {name}, as {what}.")
    return data[name]


def _not_int(value: object) -> bool:
    return isinstance(value, bool) or not isinstance(value, int)
