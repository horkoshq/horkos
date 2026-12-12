"""check_turn(): whether one turn's events follow the rules every engine keeps.

The rules, each a Finding's `rule` when broken:

- event_type: every event is one of the EngineEvent types.
- final_event: exactly one final event, TurnEnded or TurnFailed, and it's the last.
- message: a message's deltas, joined, equal its MessageDone text, and no deltas are left
  without a MessageDone.
- tool_call: each ToolCallFinished comes after the ToolCallStarted with its id, ids are unique,
  and no call is left open.
- usage: every TurnEnded has a Usage with no negative number.

It's a pure function of the events, so the contract suite checks every scenario with it, and the
room can run it on live turns in debug mode.
"""

from collections.abc import Sequence
from dataclasses import dataclass, fields
from decimal import Decimal
from typing import Literal, cast

from horkos.engines.events import (
    EVENT_TYPES,
    FINAL_TYPES,
    MessageDone,
    TextDelta,
    ToolCallFinished,
    ToolCallStarted,
    TurnEnded,
)
from horkos.engines.usage import Usage

type TurnRule = Literal["event_type", "final_event", "message", "tool_call", "usage"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Finding:
    """One broken rule in a turn's events."""

    rule: TurnRule
    """Which rule, as the module docstring lists them."""
    index: int | None
    """The position of the event at fault, from 0, or None when the turn as a whole is."""
    message: str
    """What's wrong, in a sentence."""


def check_turn(events: Sequence[object]) -> tuple[Finding, ...]:
    """Every broken rule in `events`, one turn's events in order. Empty when the turn is sound."""
    found: list[Finding] = []
    known = [(index, event) for index, event in enumerate(events) if isinstance(event, EVENT_TYPES)]
    for index, event in enumerate(events):
        if not isinstance(event, EVENT_TYPES):
            message = f"A {type(event).__name__} isn't an event."
            found.append(Finding(rule="event_type", index=index, message=message))
    found += _final(events)
    found += _messages(known)
    found += _tool_calls(known)
    found += _usage(known)
    return tuple(found)


def _final(events: Sequence[object]) -> list[Finding]:
    finals = [index for index, event in enumerate(events) if isinstance(event, FINAL_TYPES)]
    if not finals:
        message = "The turn has no final event: it must end with TurnEnded or TurnFailed."
        return [Finding(rule="final_event", index=None, message=message)]
    found: list[Finding] = []
    if len(finals) > 1:
        where = ", ".join(str(index) for index in finals)
        message = f"The turn has {len(finals)} final events, at {where}: it must have one."
        found.append(Finding(rule="final_event", index=finals[1], message=message))
    last = len(events) - 1
    if finals[-1] != last:
        name = type(events[last]).__name__
        message = f"A {name} comes after the final event: the final event must be the last."
        found.append(Finding(rule="final_event", index=last, message=message))
    return found


def _messages(known: Sequence[tuple[int, object]]) -> list[Finding]:
    found: list[Finding] = []
    pending: list[str] = []
    first_delta: int | None = None
    for index, event in known:
        if isinstance(event, TextDelta):
            first_delta = index if first_delta is None else first_delta
            pending.append(event.text)
        elif isinstance(event, MessageDone):
            joined = "".join(pending)
            if pending and joined != event.text:
                message = f"MessageDone has {event.text!r}, but its deltas join to {joined!r}."
                found.append(Finding(rule="message", index=index, message=message))
            pending, first_delta = [], None
    if pending:
        message = "These deltas have no MessageDone: every message must end with one."
        found.append(Finding(rule="message", index=first_delta, message=message))
    return found


def _tool_calls(known: Sequence[tuple[int, object]]) -> list[Finding]:
    found: list[Finding] = []
    started: set[str] = set()
    open_calls: dict[str, int] = {}
    for index, event in known:
        if isinstance(event, ToolCallStarted):
            call_id = event.call.id
            if call_id in started:
                message = f"Tool call {call_id} starts twice: each call needs its own id."
                found.append(Finding(rule="tool_call", index=index, message=message))
            started.add(call_id)
            open_calls[call_id] = index
        elif isinstance(event, ToolCallFinished) and open_calls.pop(event.call_id, None) is None:
            message = f"Tool call {event.call_id} finishes, but no open call has that id."
            found.append(Finding(rule="tool_call", index=index, message=message))
    for call_id, index in open_calls.items():
        message = f"Tool call {call_id} never finishes: every started call needs a result."
        found.append(Finding(rule="tool_call", index=index, message=message))
    return found


def _usage(known: Sequence[tuple[int, object]]) -> list[Finding]:
    found: list[Finding] = []
    for index, event in known:
        if not isinstance(event, TurnEnded):
            continue
        usage = cast(object, event.usage)
        if not isinstance(usage, Usage):  # An engine without a type checker can pass None.
            message = "TurnEnded has no Usage: every ended turn reports what it used."
            found.append(Finding(rule="usage", index=index, message=message))
            continue
        negative = [
            each.name
            for each in fields(usage)
            if isinstance(value := getattr(usage, each.name), int | Decimal)
            and not isinstance(value, bool)
            and value < 0
        ]
        if negative:
            message = f"TurnEnded's usage has a negative {', '.join(negative)}."
            found.append(Finding(rule="usage", index=index, message=message))
    return found
