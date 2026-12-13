"""The text format: a record for a person reading a terminal, one line plus an error's fix.

`horkos logs` and the console use it; the files hold JSON (horkos.logs.record). Every value is
shown on one line, with control characters escaped, so nothing logged can fake a record or move
the terminal's cursor.
"""

import json
import logging
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import cast

from horkos.logs.record import structured


def shown(value: object) -> str:
    """A value for a `key=value` pair, quoted when it has spaces, quotes or control characters,
    so no value can fake a second line. Lists and mappings as compact JSON."""
    if not isinstance(value, str):  # JSON escapes every control character itself.
        return json.dumps(value, separators=(",", ":"))
    plain = value and all(c.isprintable() and not c.isspace() and c != '"' for c in value)
    return value if plain else json.dumps(value)


def render_text(
    line: Mapping[str, object],
    *,
    utc: bool = False,
    tracebacks: bool = False,
    full_date: bool = False,
    paint: Callable[[str, str], str] = lambda level, text: text,
) -> str:
    """A record for a person: time, level, message, then the event, context and fields as
    key=value; for an error, a `fix:` line and a line with the code, id and docs link, then the
    traceback when `tracebacks`. Local time unless `utc`. `paint` colours by level."""
    when = datetime.fromisoformat(str(line["time"]))
    when = when if utc else when.astimezone()
    stamp = when.strftime("%Y-%m-%d %H:%M:%S.%f" if full_date else "%H:%M:%S.%f")[:-3]
    level = str(line["level"])
    pairs = {"event": line["event"], **cast(dict[str, object], line.get("context") or {})}
    pairs |= cast(dict[str, object], line.get("fields") or {})
    text = " ".join(f"{key}={shown(value)}" for key, value in pairs.items())
    rows = [f"{stamp} {paint(level, f'{level:<8}')}{json_safe(str(line['message']))}  {text}"]
    error = cast(dict[str, object], line.get("error") or {})
    if error:
        rows.append(f"  fix: {json_safe(str(error.get('fix', '')))}")
        found = (error.get("code"), error.get("id"), error.get("docs"))
        rows.append(json_safe("  code: {} · id: {} · {}".format(*found)))
        if tracebacks and error.get("traceback"):
            rows.extend(f"  {json_safe(each)}" for each in str(error["traceback"]).splitlines())
    return "\n".join(rows)


def json_safe(text: str) -> str:
    """`text` on one line, safe for a terminal: a line break or any other control character is
    shown escaped, as \\n or \\x1b, never written, so a value can't fake a line or move the
    cursor."""
    return "".join(char if char.isprintable() else escape(char) for char in text)


def escape(char: str) -> str:
    if char in "\n\r\t":
        return json.dumps(char)[1:-1]
    return f"\\x{ord(char):02x}" if ord(char) < 0x100 else f"\\u{ord(char):04x}"


class TextFormatter(logging.Formatter):
    """render_text for a terminal: tracebacks only when the console logs at debug level."""

    def __init__(self, *, utc: bool = False, tracebacks: bool = False) -> None:
        super().__init__()
        self.utc, self.tracebacks = utc, tracebacks

    def format(self, record: logging.LogRecord) -> str:
        return render_text(structured(record), utc=self.utc, tracebacks=self.tracebacks)
