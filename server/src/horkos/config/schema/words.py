"""The schema's keywords in words, as the reference page and explain print them."""

from typing import Any

from horkos.config.schema.node import SchemaNode

_TYPES = {
    "string": "text",
    "integer": "whole number",
    "number": "number",
    "boolean": "true or false",
    "array": "list",
    "object": "section",
    "null": "null",
}


SECTIONS_BY_NAME = "sections by name"
"""The type of a mapping whose keys are names the user chose, such as models.presets."""


def type_words(node: SchemaNode) -> str:
    """The type in words: text, whole number, true or false, list, section or sections by
    name."""
    name = node.first("type")
    if name == "object" and isinstance(node.first("additionalProperties"), dict):
        return SECTIONS_BY_NAME
    if name is not None:
        return _TYPES[name]
    options = [_TYPES[each["type"]] for each in node.first("anyOf", []) if "type" in each]
    return " or ".join(options) if options else "section"


def limits_words(node: SchemaNode) -> list[str]:
    """Short limits on the value: 1 to 65535, 1 to 32 characters, at least 1 item."""
    limits: list[str] = []
    low, high = node.first("minimum"), node.first("maximum")
    if low is not None and high is not None:
        limits.append(f"{low} to {high}")
    shortest, longest = node.first("minLength"), node.first("maxLength")
    for each in node.first("anyOf", []):
        shortest = each.get("minLength", shortest)
        longest = each.get("maxLength", longest)
    if longest is not None:
        limits.append(f"{shortest or 0} to {longest} characters")
    elif shortest:
        limits.append("not empty")
    fewest = node.first("minItems")
    if fewest:
        limits.append(f"at least {fewest} {'item' if fewest == 1 else 'items'}")
    return limits


def rules_words(node: SchemaNode) -> list[str]:
    """Every other rule as a sentence: a not, a maxContains, each patternErrorMessage."""
    rules: list[str] = []
    for refused in node.every("not"):
        rules.append(f"Can't be {_join([value_text(v) for v in refused['enum']], 'or')}.")
    most, contains = node.first("maxContains"), node.first("contains")
    if most is not None and contains:
        (key, rule), *_ = contains["properties"].items()
        rules.append(f"At most {most} can have {key}: {value_text(rule['const'])}.")
    rules.extend(node.every("patternErrorMessage"))
    rules.extend(
        each["patternErrorMessage"]
        for each in node.first("anyOf", [])
        if "patternErrorMessage" in each
    )
    for names in node.every("propertyNames"):
        rules.append(f"Names: {names['patternErrorMessage']}")
    return rules


def _join(words: list[str], last: str) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} {last} {words[-1]}"


def value_text(value: Any) -> str:
    """A single value as YAML writes it: true, null, 8787 or ~/code/acme."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return str(value).lower()
    return str(value)
