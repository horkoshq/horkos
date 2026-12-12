"""JsonData, the type of plain JSON values, and json_problem(), which checks a value is one.

The ledger stores event payloads as JSON, and the engines pass tool schemas, arguments and
results as JSON. Both use this one type and this one check, so a value one accepts the other
accepts too. Plain means what `json.dumps` writes back unchanged: str, int, float, bool, None,
lists and dicts with string keys. No tuples, sets, bytes, NaN or infinity.
"""

import math
from collections.abc import Mapping, Sequence

type JsonData = str | int | float | bool | Sequence[JsonData] | Mapping[str, JsonData] | None

MAX_DEPTH = 100
"""The deepest a value may nest. Deeper values are refused rather than risking a recursion error."""


def json_problem(value: object, what: str = "value", depth: int = 0) -> str | None:
    """Why `value` isn't plain JSON data, in a sentence that names it as `what`, or None.

    It never raises, so each caller wraps the sentence in its own error type.
    """
    if depth > MAX_DEPTH:
        return f"The {what} is nested more than {MAX_DEPTH} levels deep."
    if value is None or isinstance(value, str | bool | int):
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return f"The {what} holds {value}, which JSON can't represent."
    if isinstance(value, float):
        return None
    if isinstance(value, list):
        items: list[object] = value  # pyright: ignore[reportUnknownVariableType]
        return next(
            (found for item in items if (found := json_problem(item, what, depth + 1))), None
        )
    if isinstance(value, dict):
        pairs: dict[object, object] = value  # pyright: ignore[reportUnknownVariableType]
        for key, item in pairs.items():
            if not isinstance(key, str):
                return f"The {what} has a key that isn't a string: {key!r}."
            if found := json_problem(item, what, depth + 1):
                return found
        return None
    return f"The {what} holds a {type(value).__name__}, which isn't plain JSON data."
