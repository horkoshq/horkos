"""Placeholders: the {names} that a Say's text and a CallTool's string arguments may hold, filled
in when the action runs.

- {agent}: the agent's id, such as reviewer.
- {input}: the turn's input text.
- {turn}: the session's turn number, from 1.
- {last_result}: the content of the last tool result in this turn, or nothing before the first.

A format spec works as in str.format: {input:.80} is the input's first 80 characters. Write {{
and }} for a brace itself. An unknown name, or a spec that can't fit its value, is refused when
the action is made, so a typo is a parse error and never a silent blank.
"""

import string
from collections.abc import Mapping
from dataclasses import asdict, dataclass

from horkos.json_data import JsonData

NAMES = ("agent", "input", "turn", "last_result")
"""Every placeholder name, in the order the docs list them."""

_KNOWN = "{agent}, {input}, {turn} or {last_result}"
_FORMATTER = string.Formatter()


@dataclass(frozen=True, slots=True, kw_only=True)
class PlaceholderValues:
    """What each placeholder stands for in one turn."""

    agent: str
    """The agent's id."""
    input: str
    """The turn's input text."""
    turn: int
    """The session's turn number, from 1."""
    last_result: str = ""
    """The content of the last tool result in this turn, or empty before the first."""


SAMPLE = PlaceholderValues(agent="reviewer", input="Review it.", turn=1, last_result="Done.")
"""Values to try a text with when it's made, so a spec that can't fit fails then."""


def check_placeholders(text: str) -> None:
    """Raise ValueError, saying why, when `text` names an unknown placeholder or can't be
    filled, such as for a lone brace."""
    try:
        fields = [name for _, name, _, _ in _FORMATTER.parse(text) if name is not None]
    except ValueError:
        raise ValueError(
            f"{text!r} has a lone {{ or }}: write {{{{ or }}}} for a brace itself."
        ) from None
    for name in fields:
        if name not in NAMES:
            raise ValueError(
                f"{{{name}}} isn't a placeholder: use {_KNOWN}, or write {{{{ and }}}} for braces."
            )
    try:
        fill(text, SAMPLE)
    except (ValueError, KeyError, IndexError, AttributeError) as error:
        raise ValueError(f"{text!r} can't be filled in: {error}.") from None


def fill(text: str, values: PlaceholderValues) -> str:
    """`text` with each placeholder replaced by its value."""
    return text.format_map(asdict(values))


def check_json_placeholders(value: JsonData) -> None:
    """check_placeholders() on every string inside `value`, keys excepted."""
    for text in _strings(value):
        check_placeholders(text)


def fill_json(value: JsonData, values: PlaceholderValues) -> JsonData:
    """A copy of `value` with every string in it filled in. Keys stay as written."""
    if isinstance(value, str):
        return fill(value, values)
    if isinstance(value, list):
        return [fill_json(item, values) for item in value]
    if isinstance(value, Mapping):
        return {key: fill_json(item, values) for key, item in value.items()}
    return value


def _strings(value: JsonData) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [text for item in value for text in _strings(item)]
    if isinstance(value, Mapping):
        return [text for item in value.values() for text in _strings(item)]
    return []
