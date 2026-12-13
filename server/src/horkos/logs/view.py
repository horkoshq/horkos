"""How `horkos logs` prints a record for a person, and one error's story with --error.

render_text escapes every control character a record holds, so a value in a record can't move
the cursor or fake a line on the terminal; only the colour codes added here are written raw.
"""

from collections.abc import Callable
from pathlib import Path
from typing import cast

from horkos.logs.reader import Line, Tally, error_of
from horkos.logs.text import render_text
from horkos.output import Console, ToneName
from horkos.output.tones import tone, tone_codes

TONE_OF = {
    "debug": ToneName.QUIET,
    "info": ToneName.INFO,
    "warning": ToneName.ATTENTION,
    "error": ToneName.DANGER,
    "critical": ToneName.DANGER,
}


def painter(out: Console) -> Callable[[str, str], str]:
    def paint(level: str, text: str) -> str:
        name = TONE_OF.get(level.strip(), ToneName.NEUTRAL)
        return out.paint(text, tone_codes(tone(name), bold=level.strip() == "critical"))

    return paint


def show_line(out: Console, line: Line, *, utc: bool, tracebacks: bool = False) -> None:
    text = render_text(line, utc=utc, full_date=True, tracebacks=tracebacks, paint=painter(out))
    for row in text.splitlines():  # render_text escapes every control character in the record.
        out.emit(row)


def show_error(out: Console, found: Line, before: list[Line], how: str, *, utc: bool) -> None:
    """The error in full: the record with its traceback, then why, what it touched, what Horkos
    did; then what led up to it."""
    error = error_of(found)
    out.heading(f"Error {error.get('id')}: {error.get('code')}")
    show_line(out, found, utc=utc, tracebacks=True)
    chain = cast(list[dict[str, object]], error.get("cause_chain") or [])
    rows = [("Affected", str(error.get("affected") or "nothing named")),
            ("Horkos did", str(error.get("action") or "nothing")),
            ("Type", str(error.get("type")))]  # fmt: skip
    rows += [(f"Caused by {index}", f"{link.get('type')}: {link.get('message')}")
             for index, link in enumerate(chain[1:], 1)]  # fmt: skip
    out.emit("")
    out.facts(rows)
    count = plural(len(before), "record")
    out.heading(f"Before it: {count} from the two minutes before, {how}")
    for line in before:
        show_line(out, line, utc=utc)
    command = "horkos logs --since 10m --level warning"
    out.summary("That's all the logs hold about it.", command, "for everything around it")


def hint(out: Console, folder: Path, shown: list[Line], tally: Tally) -> None:
    """How many records matched, then how to go further: the last error in full, or how to
    narrow down."""
    count = f"{plural(len(shown), 'record')} from {folder}."
    if tally.skipped:
        count += f" Skipped {plural(tally.skipped, 'partial line')}."
    errors = [str(error_of(line)["id"]) for line in shown if error_of(line).get("id")]
    if errors:
        out.summary(count, f"horkos logs --error {errors[-1]}", "to see the last error in full")
    else:
        narrow = "horkos logs --level warning --since 1h"
        out.summary(count, narrow, "to narrow down, or add --event, --agent or --grep")


def plural(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"
