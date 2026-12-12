"""One entry for each key of horkos.yaml, read from the schema: what the reference page and
`horkos config explain` print.

Nothing here is written by hand. Each description, type, default and rule comes from
build_schema(), which reads them from the models, so the page, explain and an editor's hover
always say the same thing.
"""

import re
from dataclasses import dataclass
from typing import Any, cast

from horkos.config.loader import FILE_ONLY, KeyPath, variable_for
from horkos.config.loader.keys import ListOf, MapOf, Node, config_keys
from horkos.config.schema.build import build_schema
from horkos.config.schema.node import Schema, SchemaNode
from horkos.config.schema.words import SECTIONS_BY_NAME, limits_words, rules_words, type_words

_INDEX = re.compile(r"\[\d+\]")
NAME_PART = "<name>"
"""Stands for a name the user chose, in a facts path: models.presets.<name>.model."""


@dataclass(frozen=True)
class KeyFacts:
    """What the schema says about one key, such as server.port or agents[].role."""

    path: str
    """The key path, with [] for an item of a list and <name> for a name the user chose:
    agents[].role, models.presets.<name>.model."""
    description: str
    type: str
    """The type, in words: text, whole number, true or false, list, section, or sections by
    name."""
    required: bool
    has_default: bool
    default: Any
    allowed: tuple[Any, ...]
    """The only values allowed, or () when any value of the type is, within the limits."""
    limits: tuple[str, ...]
    """Short limits on the value, such as 1 to 65535 or 1 to 32 characters."""
    rules: tuple[str, ...]
    """Every other rule, as a sentence, such as Can't be operator, all, everyone or room."""
    environment: str | None
    """The variable that overrides it, or None for a list, a key in one, a section, a key under
    a name the user chose, or a key only the file can set, such as version."""
    example: Any
    only_when: str
    """The condition under which the key applies, such as kind is claude-code, or ""."""

    @property
    def holds_keys(self) -> bool:
        """Whether this is a section, a list or sections by name, which hold keys rather than
        one value."""
        return self.type in ("section", "list", SECTIONS_BY_NAME)

    @property
    def is_top(self) -> bool:
        """Whether this is a key at the top of the file: a section, or version."""
        return "." not in self.path and "[" not in self.path


def facts_pattern(path: KeyPath | str) -> str:
    """The facts path for a key path: agents[1].role becomes agents[].role, and
    models.presets.careful.model becomes models.presets.<name>.model."""
    steps: list[str] = []
    node: Node = config_keys()
    for step in _INDEX.sub("[]", str(path)).split(".") if str(path) else []:
        key, bracket, indexes = step.partition("[")
        if isinstance(node, MapOf):
            node, key = node.item, NAME_PART
        else:
            node = node.get(key) if isinstance(node, dict) else None
        for _ in range(step.count("[]")):
            node = node.item if isinstance(node, ListOf) else None
        steps.append(key + bracket + indexes)
    return ".".join(steps)


def config_facts(schema: Schema | None = None) -> tuple[KeyFacts, ...]:
    """Every key of horkos.yaml, sections first in each group, in the schema's order."""
    schema = build_schema() if schema is None else schema
    found: list[KeyFacts] = []
    _walk(SchemaNode([schema], schema["$defs"]), "", (), found, in_list=False, only_when="")
    return tuple(found)


def find_facts(path: str, facts: tuple[KeyFacts, ...] | None = None) -> KeyFacts | None:
    """The facts for `path`, such as server.port or agents[1].role, or None."""
    pattern = facts_pattern(path)
    return next((each for each in facts or config_facts() if each.path == pattern), None)


def _walk(
    node: SchemaNode,
    prefix: str,
    parts: tuple[str, ...],
    found: list[KeyFacts],
    *,
    in_list: bool,
    only_when: str,
) -> None:
    """Add the facts of every key below `node`, a section or a list's item."""
    children: dict[str, tuple[list[Schema], str]] = {}
    for properties in node.every("properties"):
        for name, fragment in properties.items():
            children.setdefault(name, ([], only_when))[0].append(fragment)
    for condition, then in _conditional(node):
        for name, fragment in node.child([then]).first("properties", {}).items():
            if name not in children:  # kind, which every branch names, is said once above.
                children[name] = ([fragment], condition)
    required = {name for names in node.every("required") for name in names}
    for name, (fragments, condition) in children.items():
        path, key_parts = f"{prefix}{name}", (*parts, name)
        child = node.child(fragments)
        found.append(_facts(child, path, key_parts, name in required, in_list, condition))
        if child.first("type") == "object":
            _walk(child, f"{path}.", key_parts, found, in_list=in_list, only_when=condition)
        items = child.every("items")
        if items:
            _walk(node.child(items), f"{path}[].", key_parts, found, in_list=True, only_when="")
        named = [
            cast(Schema, each)
            for each in child.every("additionalProperties")
            if isinstance(each, dict)
        ]
        if named:
            prefix_named = f"{path}.{NAME_PART}."
            _walk(node.child(named), prefix_named, key_parts, found, in_list=True, only_when="")


def _conditional(node: SchemaNode) -> list[tuple[str, Schema]]:
    """Each if/then branch as its condition in words and its then, such as kind is fake."""
    branches: list[tuple[str, Schema]] = []
    for fragment in node.fragments:
        for branch in fragment.get("allOf", []):
            if "if" in branch:
                (key, rule), *_ = branch["if"]["properties"].items()
                branches.append((f"{key} is {rule['const']}", branch["then"]))
    return branches


def _facts(
    node: SchemaNode,
    path: str,
    parts: tuple[str, ...],
    required: bool,
    in_list: bool,
    only_when: str,
) -> KeyFacts:
    """The facts of the key at `path`; its example is the first in examples, or its default."""
    kind = type_words(node)
    default = node.first("default")
    examples: list[Any] = node.first("examples") or []
    return KeyFacts(
        path=path,
        description=node.first("description", ""),
        type=kind,
        required=required,
        has_default=any("default" in each for each in node.fragments),
        default=default,
        allowed=tuple(node.first("enum") or node.every("const")[:1]),
        limits=tuple(limits_words(node)),
        rules=tuple(rules_words(node)),
        environment=None
        if kind in ("section", "list", SECTIONS_BY_NAME) or in_list or KeyPath(parts) in FILE_ONLY
        else variable_for(KeyPath(parts)),
        example=examples[0] if examples else default,
        only_when=only_when,
    )
