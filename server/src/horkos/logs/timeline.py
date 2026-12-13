"""An error's story for `horkos logs --error <id>`: its record, and what led up to it.

The timeline is the records from the two minutes before the error that share its request, turn,
agent or unit. When none does, as for a request that failed at once, with nothing else logged
about it at info level, it's the records of the process that logged the error.
"""

from collections.abc import Iterable
from datetime import timedelta
from typing import cast

from horkos.logs.reader import Line, context_of, error_of, when

TIMELINE = timedelta(minutes=2)
"""How far before an error `horkos logs --error` looks for what led up to it."""
SHARED = ("request_id", "turn", "agent", "unit")
"""The context keys that tie a record to an error in its timeline."""
SAME_CONTEXT, SAME_PROCESS = "with the same context", "from the same process"
"""What a timeline holds: the records that share the error's context, or, when none does, the
records of the process that logged it."""
LAST = 20
"""The most records a timeline of the process keeps, the latest: a busy server writes many that
have nothing to do with the error."""


def find_error(lines: Iterable[Line], error_id: str) -> tuple[Line | None, list[Line], str]:
    """The record of the error `error_id`, and its timeline: the records in the two minutes
    before it, oldest first, and which they are (see timeline)."""
    window: list[Line] = []
    for line in lines:
        if error_of(line).get("id") == error_id:
            return (line, *timeline(line, window))
        window.append(line)
    return None, [], SAME_CONTEXT


def timeline(error: Line, before: list[Line]) -> tuple[list[Line], str]:
    """The records in `before` from the two minutes before `error` that share its request, turn,
    agent or unit; or, when none does, those its process wrote, such as a failed request's at
    info level, where only the error itself names the request."""
    start = when(error) - TIMELINE
    window = [line for line in before if when(line) >= start]
    context = context_of(error)
    keys = [(key, context[key]) for key in SHARED if key in context]
    shared = [line for line in window
              if any(context_of(line).get(key) == value for key, value in keys)]  # fmt: skip
    if shared:
        return shared, SAME_CONTEXT
    pid = _pid(error)
    mine = [line for line in window if _pid(line) == pid]
    if len(mine) > LAST:
        return mine[-LAST:], f"{SAME_PROCESS}, the last {LAST} of {len(mine)}"
    return mine, SAME_PROCESS


def _pid(line: Line) -> object:
    return cast(dict[str, object], line.get("process") or {}).get("pid")
