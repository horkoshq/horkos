"""log_error: one error, logged once, with everything someone needs to fix it.

The record's `error` object answers the questions a person debugging asks, in order:
- code: what kind of failure, a stable code from horkos.errors, and `docs`, the page about it;
- id: which occurrence, the one the user was shown, the key to `horkos logs --error <id>`;
- type and cause_chain: why, each exception from the one raised down through what caused it;
- affected: what the failure touched, such as a unit, an agent or a request;
- action: what Horkos did next: retried, stopped the turn, refused the request, nothing;
- fix: what the user can do;
- traceback: where in the code, in the file only (shown on screen at debug level only).

Log an error once, at the boundary that handles it: the command, the HTTP error middleware, the
engine runner. Never at every layer it passes through, so one failure is one record. The cause
chain follows Python's own rule: "An explicitly chained exception in __cause__ is always shown
when present. An implicitly chained exception in __context__ is shown only if __cause__ is None
and __suppress_context__ is false". Notes added with add_note() are kept with their exception.
Source, checked 13 Dec 2026: https://docs.python.org/3/library/exceptions.html
"""

import logging
import secrets
from collections.abc import Sequence
from typing import cast

from horkos.errors import code_of, lookup
from horkos.logs.emit import event_logger, record_extra
from horkos.logs.events import EVENTS, Level

MAX_CHAIN = 16
"""The most exceptions a cause chain holds, so a loop of causes can't grow a record forever."""

LEVEL_NUMBERS: dict[Level, int] = {
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "warning": logging.WARNING,
    "error": logging.ERROR,
    "critical": logging.CRITICAL,
}


def new_error_id() -> str:
    """8 random hex digits: short enough to read out, and with 2^32 values, unlikely to repeat
    among the errors a logs folder keeps."""
    return secrets.token_hex(4)


def type_name(error: BaseException) -> str:
    """The exception's class, with its module unless it's a built-in: horkos.state.StateLocked."""
    kind = type(error)
    module = kind.__module__
    return kind.__qualname__ if module == "builtins" else f"{module}.{kind.__qualname__}"


def message_of(error: BaseException) -> str:
    """What happened, in the error's own words: its `what` when it has one, else its text."""
    what = getattr(error, "what", None)
    text = what if isinstance(what, str) and what else str(error)
    return text or f"{type(error).__name__} with no message."


def fix_of(error: BaseException) -> str:
    """What the error says to do: its `fix`, or its `fixes` joined, or ""."""
    fix = getattr(error, "fix", None)
    if isinstance(fix, str):
        return fix
    fixes = getattr(error, "fixes", None)
    if isinstance(fixes, Sequence) and not isinstance(fixes, str):
        return " Or: ".join(str(each) for each in cast(Sequence[object], fixes))
    return ""


def cause_chain(error: BaseException) -> list[dict[str, object]]:
    """`error`, then what caused it, then what caused that: each with its type and message."""
    chain: list[dict[str, object]] = []
    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen and len(chain) < MAX_CHAIN:
        seen.add(id(current))
        link: dict[str, object] = {"type": type_name(current), "message": message_of(current)}
        notes = getattr(current, "__notes__", None)
        if isinstance(notes, list) and notes:
            link["notes"] = [str(note) for note in cast(list[object], notes)]
        chain.append(link)
        cause = current.__cause__
        current = (
            cause if cause is not None or current.__suppress_context__ else current.__context__
        )
    return chain


def error_object(
    error: BaseException, *, affected: str | None, action: str, error_id: str | None = None
) -> dict[str, object]:
    """The record's `error` object, without the traceback, which the record adds."""
    entry = lookup(code_of(error))
    error_id = error_id or new_error_id()
    return {
        "code": entry.code,
        "id": error_id,
        "type": type_name(error),
        "cause_chain": cause_chain(error),
        "affected": affected,
        "action": action,
        "fix": (fix_of(error) or entry.fixes[0]).replace("<id>", error_id),
        "docs": entry.docs,
    }


def log_error(
    error: BaseException,
    *,
    event: str,
    affected: str | None = None,
    action: str,
    level: Level = "error",
    **fields: object,
) -> str:
    """Log `error` once, as the `event` at `level`, and return its id for the user to see.
    `affected` is what it touched, `action` what Horkos did next; `fields` are the event's own
    values. The message is the error's own words."""
    found = EVENTS.get(event)
    if found is not None and found.level not in (None, level):
        raise ValueError(f"{event} is registered at {found.level}, not {level}.")
    error_id = new_error_id()
    details = error_object(error, affected=affected, action=action, error_id=error_id)
    extra = record_extra(event, fields) | {"horkos_error": details}
    exc_info = (type(error), error, error.__traceback__)
    event_logger(event).log(LEVEL_NUMBERS[level], message_of(error), exc_info=exc_info, extra=extra)
    return error_id
