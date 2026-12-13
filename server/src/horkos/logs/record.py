"""A log record as Horkos writes it: one event, fully described, as one JSON object per line.

Its fields, always in this order (FIELDS), each answering one question:
- time: when, in UTC, ISO 8601 to the microsecond;
- level: how much it matters (horkos.logs.events.LEVEL_MEANINGS);
- event: what kind of thing happened, a registered name such as server.listening;
- message: what happened, in one plain sentence with the values in it;
- context: where: the request, room, agent, unit, turn, session or command in progress;
- fields: the event's own values, named and typed: counts, paths, durations, versions;
- process: which process (pid) and which area of Horkos (logger) wrote it;
- error: for an error, why and what to do (horkos.logs.errors), with the traceback.
Empty context keys are left out; error is there only for errors. The names follow OpenTelemetry's
log data model where one exists (its trace_id is reserved in context), so a later exporter maps
them directly; Horkos adds no OpenTelemetry. Source, checked 13 Dec 2026:
https://opentelemetry.io/docs/specs/otel/logs/data-model/
"""

import enum
import json
import logging
import math
from collections.abc import Mapping
from datetime import UTC, date, datetime
from pathlib import PurePath
from typing import cast

from horkos.logs.context import current_context
from horkos.logs.errors import error_object
from horkos.logs.events import strict

FIELDS = ("time", "level", "event", "message", "context", "fields", "process", "error")
LIBRARY = "library.logged"
WARNINGS = {"py.warnings": "python.warning"}
"""Python's warnings, through logging.captureWarnings, are python.warning; any other library's
record is library.logged."""
MAX_DEPTH = 8


def build(record: logging.LogRecord) -> dict[str, object]:
    """The structured record, in FIELDS' order. Call it in the thread that logged, where the
    context is: the queue handler does, before the record leaves for the writer thread."""
    event = getattr(record, "horkos_event", None) or WARNINGS.get(record.name, LIBRARY)
    line: dict[str, object] = {
        "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="microseconds"),
        "level": record.levelname.lower(),
        "event": event,
        "message": record.getMessage(),
        "context": current_context(),
        "fields": clean(getattr(record, "horkos_fields", {})),
        "process": {"pid": record.process, "logger": record.name},
    }
    error = getattr(record, "horkos_error", None)
    if error is None and record.exc_info and record.exc_info[1] is not None:
        error = error_object(record.exc_info[1], affected=None, action=f"logged by {record.name}")
    if isinstance(error, dict):
        error = dict(cast(dict[str, object], error))
        if record.exc_info:
            error["traceback"] = logging.Formatter().formatException(record.exc_info)
        line["error"] = error
    return line


def structured(record: logging.LogRecord) -> dict[str, object]:
    """The record built by the queue handler, or built now for one that skipped it."""
    found = getattr(record, "horkos", None)
    return cast(dict[str, object], found) if isinstance(found, dict) else build(record)


def clean(value: object, depth: int = 0) -> object:
    """`value` as JSON can hold it, keeping its type: paths, times and enums as text, mappings
    and lists as such. Any other object raises under HORKOS_LOG_STRICT=1 and is otherwise named
    by its type only, never printed: its text could hold anything."""
    if value is None or isinstance(value, bool | int | str):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, PurePath):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, enum.Enum):
        return clean(value.value, depth)
    if depth < MAX_DEPTH and isinstance(value, Mapping):
        items = cast(Mapping[object, object], value).items()
        return {str(key): clean(each, depth + 1) for key, each in items}
    if depth < MAX_DEPTH and isinstance(value, list | tuple | set | frozenset):
        return [clean(each, depth + 1) for each in cast(list[object], value)]
    if strict():
        raise TypeError(f"A log field can't hold a {type(value).__name__}: pass its parts.")
    return f"<{type(value).__name__}>"


class JsonFormatter(logging.Formatter):
    """One JSON object per line: the file's format, and stderr's when it isn't a terminal."""

    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(structured(record), ensure_ascii=True, separators=(",", ":"))
