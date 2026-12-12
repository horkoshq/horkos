"""schema_problems(): whether tool arguments fit a tool's JSON Schema, for the tool-call rule.

It knows the keywords tool schemas use: type, enum, const, properties, required,
additionalProperties and items. It ignores every other keyword, so a value it passes may still
fail a full validator: the suite checks what an engine could get wrong, not the schema's every
detail. The standard library only, so the suite needs no validator package.
"""

from collections.abc import Mapping, Sequence
from typing import cast

from horkos.json_data import JsonData

TYPES: dict[str, tuple[type, ...]] = {
    "object": (dict,),
    "array": (list,),
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "null": (type(None),),
}


def _fits_type(value: JsonData, name: str) -> bool:
    if isinstance(value, bool) and name in ("integer", "number"):
        return False
    return isinstance(value, TYPES.get(name, (object,)))


def schema_problems(value: JsonData, schema: Mapping[str, JsonData], where: str = "") -> list[str]:
    """Each way `value` breaks `schema`, as a sentence naming where, such as `arguments.query`."""
    here = where or "the arguments"
    problems: list[str] = []
    wanted = schema.get("type")
    names = [wanted] if isinstance(wanted, str) else wanted if isinstance(wanted, list) else []
    if names and not any(isinstance(name, str) and _fits_type(value, name) for name in names):
        problems.append(f"{here} should be {' or '.join(map(str, names))}, got {value!r}.")
        return problems
    enum = schema.get("enum")
    if isinstance(enum, list) and value not in enum:
        problems.append(f"{here} should be one of {enum!r}, got {value!r}.")
    if "const" in schema and value != schema["const"]:
        problems.append(f"{here} should be {schema['const']!r}, got {value!r}.")
    if isinstance(value, Mapping):
        problems += _object_problems(value, schema, where)
    if isinstance(value, Sequence) and not isinstance(value, str):
        items = schema.get("items")
        if isinstance(items, Mapping):
            for index, item in enumerate(value):
                problems += schema_problems(item, items, f"{where}[{index}]")
    return problems


def _object_problems(
    value: Mapping[str, JsonData], schema: Mapping[str, JsonData], where: str
) -> list[str]:
    problems: list[str] = []
    prefix = f"{where}." if where else ""
    properties = schema.get("properties")
    known = cast(Mapping[str, JsonData], properties if isinstance(properties, Mapping) else {})
    required = schema.get("required")
    for name in required if isinstance(required, list) else []:
        if isinstance(name, str) and name not in value:
            problems.append(f"{prefix}{name} is required, and missing.")
    extra = schema.get("additionalProperties", True)
    for name, item in value.items():
        inner = known.get(name)
        if isinstance(inner, Mapping):
            inner_schema = cast(Mapping[str, JsonData], inner)
            problems += schema_problems(item, inner_schema, f"{prefix}{name}")
        elif extra is False:
            problems.append(f"{prefix}{name} isn't a property the schema allows.")
        elif isinstance(extra, Mapping):
            problems += schema_problems(item, extra, f"{prefix}{name}")
    return problems
