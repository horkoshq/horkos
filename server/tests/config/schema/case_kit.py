"""How the conformance corpus in cases.py is written: a Case, and the builders that make one."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from tests.config.examples import Data, minimal

ROLE = "roles/reviewer.md"
REMOVE = object()
"""Set as a value, removes the key."""


@dataclass(frozen=True)
class Case:
    name: str
    data: Data
    valid: bool
    keys: tuple[str, ...]
    """The keys it exercises, as config_facts() names them, such as agents[].role."""
    cant_express: str = ""
    """The CANT_EXPRESS rule it shows, when the loader and the schema disagree on it."""
    files: tuple[str, ...] = field(default=(ROLE,))
    """The role files and fake engine scripts to create beside horkos.yaml."""
    contents: Mapping[str, str] = field(default_factory=dict[str, str])
    """The text of each file in `files` that holds more than test_conformance.py's default."""


def setting(path: str, value: Any, data: Data | None = None) -> Data:
    """`data`, or the minimal config, with `path`, such as agents[0].id, set to `value`, or
    removed when `value` is REMOVE."""
    data = minimal() if data is None else data
    *outer, last = path.replace("[0]", ".0").split(".")
    node: Any = data
    for step in outer:
        node = node[int(step)] if step.isdigit() else node.setdefault(step, {})
    if value is REMOVE:
        del node[last]
    else:
        node[last] = value
    return data


def ok(name: str, keys: str, data: Data, **extra: Any) -> Case:
    return Case(name, data, True, tuple(keys.split()), **extra)


def bad(name: str, keys: str, data: Data, **extra: Any) -> Case:
    return Case(name, data, False, tuple(keys.split()), **extra)


def agents(*items: dict[str, Any]) -> Data:
    return setting("agents", list(items))


def agent(agent_id: str, **extra: Any) -> dict[str, Any]:
    return {"id": agent_id, "role": ROLE, **extra}
