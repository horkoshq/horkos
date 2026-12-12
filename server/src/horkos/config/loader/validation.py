"""Turns Pydantic's validation errors into problems placed at the key or value at fault.

The models' own errors keep their messages. Pydantic's built-in ones get short messages in
the project's voice, and a value of the wrong type that was written unquoted gets a fix that
says exactly what to quote.
"""

import difflib
import re
from collections.abc import Mapping
from typing import Any, cast

from pydantic import ValidationError
from pydantic_core import ErrorDetails

from horkos.config.loader.core_schema import resolve_plain
from horkos.config.loader.environment import looks_secret
from horkos.config.loader.errors import ConfigProblem, join_words
from horkos.config.loader.keys import FILE_ONLY, Keys, lookup
from horkos.config.loader.layers import Layered
from horkos.config.loader.sources import KeyPath, Origin, Part

_REPEATS = {"default_factory_not_called"}
"""Errors that only repeat another one: an agent's name can't default to an id that's missing."""

_EXPECTED = {
    "string_type": ("text", str),
    "int_type": ("a whole number", int),
    "float_type": ("a number", float),
    "bool_type": ("true or false", bool),
    "dict_type": ("a mapping", dict),
    "model_type": ("a mapping", dict),
    "model_attributes_type": ("a mapping", dict),
    "list_type": ("a list", list),
    "tuple_type": ("a list", list),
}
_YAML_1_1_BOOLS = {"yes", "no", "on", "off", "y", "n"}
_BOUNDS = {
    "greater_than_equal": ("at least", "ge"),
    "greater_than": ("more than", "gt"),
    "less_than_equal": ("at most", "le"),
    "less_than": ("less than", "lt"),
}


def validation_problems(
    error: ValidationError, layered: Layered, keys: Keys
) -> list[ConfigProblem]:
    """One problem for each of Pydantic's errors, except those that only repeat another."""
    return [
        _problem(detail, layered, keys)
        for detail in error.errors(include_url=False)
        if detail["type"] not in _REPEATS
    ]


def _problem(detail: ErrorDetails, layered: Layered, keys: Keys) -> ConfigProblem:
    code, value = detail["type"], detail["input"]
    context: dict[str, Any] = dict(detail.get("ctx") or {})
    path = _key_path(detail["loc"], layered.data)
    if "key_path" in context:
        path = KeyPath.parse(context["key_path"])
    if code == "missing":
        return _missing(path, layered.origins)
    if code == "extra_forbidden":
        source = _origin(path, layered.origins).key
        return ConfigProblem(path, source, *_unknown_key(path, keys), code)
    if code == "engine_kind_field":
        path = path.child(context["field"])
        return ConfigProblem(path, _origin(path, layered.origins).key, detail["msg"], None, code)
    if code == "union_tag_invalid":
        path = path.child(context["discriminator"].strip("'"))
        value = context["tag"]
        context["expected"] = context["expected_tags"]
        code = "literal_error"
    origin = _origin(path, layered.origins)
    message, fix = _wording(code, context, value, origin, detail["msg"])
    if origin.value.kind == "environment" and looks_secret(origin.value.name):
        message = (
            "This value isn't valid here. It isn't shown: the variable's name suggests a secret."
        )
        fix = None
    # A name the user chose, such as a preset's, is at fault itself: point at it, not its value.
    source = origin.key if detail["loc"][-1:] == ("[key]",) else origin.value
    return ConfigProblem(path, source, message, fix, detail["type"])


def _key_path(location: tuple[int | str, ...], data: Mapping[str, Any]) -> KeyPath:
    """The key path Pydantic's location means, leaving out the tags it adds for a union, and the
    [key] it adds when a name in a mapping, rather than its value, is at fault."""
    parts: list[Part] = []
    node: object = data
    if location[-1:] == ("[key]",):
        location = location[:-1]
    for index, part in enumerate(location):
        inside = _step(node, part)
        if inside is _NOWHERE and index < len(location) - 1:
            continue
        node = inside
        parts.append(part)
    return KeyPath(tuple(parts))


_NOWHERE = object()


def _step(node: object, part: int | str) -> object:
    """The value at `part` in `node`, or _NOWHERE when it has none."""
    if isinstance(node, Mapping) and part in node:
        return cast(Mapping[object, object], node)[part]
    if isinstance(node, list) and isinstance(part, int) and part < len(cast(list[object], node)):
        return cast(list[object], node)[part]
    return _NOWHERE


def _origin(path: KeyPath, origins: Mapping[KeyPath, Origin]) -> Origin:
    """Where `path` was set, or where its nearest parent was."""
    while path not in origins and path.parts:
        path = path.parent
    return origins[path]


def _missing(path: KeyPath, origins: Mapping[KeyPath, Origin]) -> ConfigProblem:
    name, parent = path.parts[-1], path.parent
    if not parent.parts:
        message, fix = (
            "This section is required, but it's missing.",
            f"Add {name}: at the top level.",
        )
    else:
        message, fix = "This key is required, but it's missing.", f"Add {name}: under {parent}."
    return ConfigProblem(path, _origin(parent, origins).key, message, fix, "missing")


def _unknown_key(path: KeyPath, keys: Keys) -> tuple[str, str]:
    name, parent = str(path.parts[-1]), path.parent
    node = lookup(keys, parent)  # Pydantic reports an unknown key only inside a model.
    real = list(node) if isinstance(node, dict) else []
    close = difflib.get_close_matches(name.lower(), real, n=1, cutoff=0.6)
    if not parent.parts:
        sections = [each for each in real if KeyPath((each,)) not in FILE_ONLY]
        message, there = (
            f"horkos.yaml has no section {name}.",
            f"The sections are {join_words(sections)}.",
        )
    else:
        message, there = f"{parent} has no key {name}.", f"Its keys are {join_words(real)}."
    fix = f"Did you mean {close[0]}? Rename it, or remove it." if close else f"Remove it. {there}"
    return message, fix


def _wording(
    code: str, context: dict[str, Any], value: object, origin: Origin, pydantic_message: str
) -> tuple[str, str | None]:
    if code in _EXPECTED:
        expected, kind = _EXPECTED[code]
        message = f"Must be {expected}, got {_describe(value, origin.plain)}."
        return message, _type_fix(kind, value, origin)
    if code in _BOUNDS:
        words, bound = _BOUNDS[code]
        return f"Must be {words} {context[bound]}, got {value}.", None
    if code == "literal_error":
        choices = join_words(_quoted(context["expected"]), "or")
        return f"Must be {choices}, got {_describe(value, None)}.", None
    if code == "string_too_short" and context["min_length"] == 1:
        return "Can't be empty.", "Give it a value."
    if code == "string_too_long":
        size = len(str(value))
        return f"Must be at most {context['max_length']} characters, but it has {size}.", None
    return pydantic_message, None


def _type_fix(kind: type, value: object, origin: Origin) -> str | None:
    """What to do about a value of the wrong type, when the way it was written explains it."""
    plain = origin.plain
    if value is None and plain == "":
        return "Give it a value."
    if kind is str and plain:
        return f"Put it in quotes: '{plain}'."
    if kind is bool and isinstance(value, str) and plain and plain.lower() in _YAML_1_1_BOOLS:
        return f"YAML 1.2 reads {plain} as text. Write true or false."
    if isinstance(value, str) and plain is None and origin.value.kind in ("file", "environment"):
        unquoted = resolve_plain(value.strip())
        if isinstance(unquoted, kind) and (kind is bool or not isinstance(unquoted, bool)):
            return f"Remove the quotes: {value.strip()}."
    return None


def _describe(value: object, plain: str | None) -> str:
    if value is None:
        return "no value"
    if isinstance(value, bool):
        return plain or str(value).lower()
    if isinstance(value, int | float):
        return f"the number {plain or value}"
    if isinstance(value, str):
        return f'the text "{value if len(value) <= 40 else value[:37] + "..."}"'
    return "a list" if isinstance(value, list | tuple) else "a mapping"


def _quoted(text: str) -> list[str]:
    return re.findall(r"'([^']*)'", text)
