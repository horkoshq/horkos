"""The checks the engine types share: names, text and JSON values, each with a clear message.

Every type in horkos.engines checks its fields when it's made, so a bad value fails where it was
written, not later inside an engine. These raise ValueError, or TypeError for a value of the
wrong type, with a sentence that names the field.
"""

import copy
import re
from collections.abc import Mapping
from typing import cast

from horkos.json_data import JsonData, json_problem

NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
"""A tool name: 1 to 64 letters, digits, underscores and hyphens, which every model API accepts."""


def check_type(what: str, value: object, expected: type | tuple[type, ...]) -> None:
    """`value` is an instance of `expected`, checked at run time for callers without a type
    checker. A bool is never taken for an int."""
    names = expected if isinstance(expected, tuple) else (expected,)
    wanted = " or ".join(each.__name__ for each in names)
    if not isinstance(value, expected) or (isinstance(value, bool) and bool not in names):
        raise TypeError(f"{what} must be {_a(wanted)}, got {_a(type(value).__name__)}.")


def _a(name: str) -> str:
    """`name` with its article: an int, a str."""
    return f"{'an' if name[0].lower() in 'aeiou' else 'a'} {name}"


def check_text(what: str, value: object, *, blank: bool = False) -> None:
    """`value` is a string, and holds more than whitespace unless `blank` allows that."""
    if not isinstance(value, str):
        raise TypeError(f"{what} must be a string, got {_a(type(value).__name__)}.")
    if not blank and not value.strip():
        raise ValueError(f"{what} must not be empty.")


def check_name(what: str, value: object) -> None:
    """`value` is a non-empty string with no whitespace or control characters."""
    check_text(what, value)
    if isinstance(value, str) and any(char.isspace() or not char.isprintable() for char in value):
        raise ValueError(f"{what} {value!r} has whitespace or a control character.")


def check_optional_name(what: str, value: object) -> None:
    """`value` is None, or a name as check_name() says."""
    if value is not None:
        check_name(what, value)


def frozen_json(what: str, value: object) -> JsonData:
    """A deep copy of `value`, after checking it's plain JSON data, so a later change to the
    caller's dict or list can't change the frozen object that holds it."""
    if problem := json_problem(value, what):
        raise ValueError(problem)
    return cast(JsonData, copy.deepcopy(value))


def frozen_object(what: str, value: object) -> Mapping[str, JsonData]:
    """Like frozen_json(), for a value that must be a JSON object."""
    check_type(f"The {what}", value, dict)
    if problem := json_problem(value, what):
        raise ValueError(problem)
    return cast(dict[str, JsonData], copy.deepcopy(value))
