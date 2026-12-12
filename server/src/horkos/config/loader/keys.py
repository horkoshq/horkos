"""The keys horkos.yaml can hold, read from the models, so nothing here repeats them."""

import types
from dataclasses import dataclass
from typing import Annotated, Union, get_args, get_origin

from pydantic import BaseModel

from horkos.config.loader.sources import KeyPath
from horkos.config.root import HorkosConfig


@dataclass(frozen=True)
class ListOf:
    """A list, such as agents, and the keys of each of its items."""

    item: "Node"


@dataclass(frozen=True)
class MapOf:
    """A mapping whose keys the user names, such as models.presets, and the keys of each of its
    values. In a key path, the name is a part like any key: models.presets.careful.model."""

    item: "Node"


type Keys = dict[str, Node]
"""A mapping's keys. Each holds a nested mapping's Keys, a ListOf, a MapOf, or None for one
value."""

type Node = Keys | ListOf | MapOf | None
"""What one key holds."""

VERSION_KEY = KeyPath(("version",))
"""The key that holds the version of the file's format."""

FILE_ONLY = frozenset({VERSION_KEY})
"""Keys only horkos.yaml itself can set: no environment variable or flag can. The version says
what format the file is written in, so it must come from the file. HORKOS_VERSION, with one
underscore, is a setting of the tool, like every name without a double underscore."""


def config_keys() -> Keys:
    """Every key of horkos.yaml. An engine's keys are those of every kind."""
    return keys_of(HorkosConfig)


def required_sections() -> list[str]:
    """The top-level sections horkos.yaml must have, in the models' order. version, which
    isn't a section, is left out."""
    return [
        name
        for name, field in HorkosConfig.model_fields.items()
        if field.is_required() and KeyPath((name,)) not in FILE_ONLY
    ]


def lookup(keys: Keys, path: KeyPath) -> Node:
    """What `path` holds: Keys, a ListOf, a MapOf or None. Raises KeyError for a path with no
    key."""
    node: Node = keys
    for part in path.parts:
        if isinstance(node, dict) and isinstance(part, str) and part in node:
            node = node[part]
        elif (isinstance(node, ListOf) and isinstance(part, int)) or (
            isinstance(node, MapOf) and isinstance(part, str)
        ):
            node = node.item
        else:
            raise KeyError(str(path))
    return node


def single_values(keys: Keys, below: KeyPath | None = None) -> list[KeyPath]:
    """The path of every key that holds one value and can be set from outside the file,
    leaving lists, named mappings and FILE_ONLY keys out."""
    below = below or KeyPath()
    paths: list[KeyPath] = []
    for name, node in keys.items():
        if isinstance(node, dict):
            paths.extend(single_values(node, below.child(name)))
        elif node is None and below.child(name) not in FILE_ONLY:
            paths.append(below.child(name))
    return paths


def keys_of(model: type[BaseModel]) -> Keys:
    """The keys of one model, and of the models inside it."""
    return {name: _node(field.annotation) for name, field in model.model_fields.items()}


def _node(annotation: object) -> Node:
    origin = get_origin(annotation)
    arguments = get_args(annotation)
    if origin is Annotated:
        return _node(arguments[0])
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return keys_of(annotation)
    if origin in (tuple, list):
        return ListOf(_node(arguments[0]))
    if origin is dict:
        return MapOf(_node(arguments[1]))
    if origin in (Union, types.UnionType):
        models = [
            each for each in arguments if isinstance(each, type) and issubclass(each, BaseModel)
        ]
        merged: Keys = {}
        for model in models:
            merged |= keys_of(model)
        return merged or None
    return None
