"""Merges the layers of the config, in order, and records where each value came from.

The layers are the models' defaults, horkos.yaml, the environment and the command-line flags,
each over the one before. Mappings merge key by key; lists and single values replace whole.
The defaults come last in code but first in order: a key no layer set is a default.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, cast

from pydantic import BaseModel

from horkos.config.loader.environment import Override
from horkos.config.loader.keys import FILE_ONLY, Keys, lookup
from horkos.config.loader.read_yaml import YamlDocument
from horkos.config.loader.sources import KeyPath, Origin, Source

type Flags = Mapping[str, tuple[object, str]]
"""The flags a command was given, by the key path each sets: {"server.port": (8800, "--port")}.
Put in only the flags the user gave."""


@dataclass(frozen=True)
class Layered:
    """The merged data, ready to validate, and the origin of every key path set in it."""

    data: Mapping[str, Any]
    origins: Mapping[KeyPath, Origin]


def layer(
    document: YamlDocument, overrides: Iterable[Override], flags: Flags, keys: Keys
) -> Layered:
    """Merge the file, then the environment's overrides, then the flags.

    Raises ValueError for a flag whose key path isn't a setting: that's a bug in the command
    that made the flags, not a problem the user can fix.
    """
    data: dict[str, Any] = dict(document.data)
    origins = dict(document.origins)
    for override in overrides:
        source = Source.environment(override.variable)
        _set(data, override.path, override.value, Origin(source, source, override.plain), origins)
    for key, (value, flag) in flags.items():
        source = Source.flag(flag)
        _set(data, _flag_path(key, flag, keys), value, Origin(source, source), origins)
    return Layered(data, origins)


def _flag_path(key: str, flag: str, keys: Keys) -> KeyPath:
    try:
        path = KeyPath.parse(key)
        node = lookup(keys, path)
    except (ValueError, KeyError):
        raise ValueError(f"{flag} sets {key!r}, which isn't a key path in horkos.yaml") from None
    if isinstance(node, dict) or any(isinstance(part, int) for part in path.parts):
        raise ValueError(f"{flag} sets {key!r}: a flag sets one setting or a whole list")
    if path in FILE_ONLY:
        raise ValueError(f"{flag} sets {key!r}, which only horkos.yaml itself can set")
    return path


def _set(
    data: dict[str, Any],
    path: KeyPath,
    value: object,
    origin: Origin,
    origins: dict[KeyPath, Origin],
) -> None:
    """Set `path` to `value`, making or copying each mapping on the way, so no shared value
    (an alias's, or the file's) changes."""
    for below in [each for each in origins if each.is_within(path)]:
        del origins[below]
    node = data
    for depth, part in enumerate(path.parts[:-1], start=1):
        child = node.get(str(part))
        copy: dict[str, Any] = {}
        if isinstance(child, dict):
            copy.update(cast(dict[str, Any], child))
        else:
            origins[KeyPath(path.parts[:depth])] = origin
        node[str(part)] = copy
        node = copy
    node[str(path.parts[-1])] = value
    for relative in _paths_in(value):
        origins[KeyPath(path.parts + relative)] = origin


def _paths_in(value: object) -> Iterable[tuple[str | int, ...]]:
    """The empty path, then the path of every key and item inside `value`."""
    yield ()
    items: Iterable[tuple[str | int, object]] = ()
    if isinstance(value, Mapping):
        items = ((str(k), v) for k, v in cast(Mapping[object, object], value).items())
    elif isinstance(value, list | tuple):
        items = enumerate(cast(list[object], value))
    for part, inner in items:
        yield from ((part, *rest) for rest in _paths_in(inner))


def sources_of(config: BaseModel, origins: Mapping[KeyPath, Origin]) -> dict[KeyPath, Source]:
    """The source of every key path in the validated config: where a layer set it, or
    default for each key no layer set."""
    return {
        KeyPath(parts): origins[KeyPath(parts)].key
        if KeyPath(parts) in origins
        else Source.default()
        for parts in _paths_in(config.model_dump())
        if parts
    }
