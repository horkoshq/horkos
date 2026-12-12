"""One line per event: seq, local time, type, actor, stream, and the payload cut to fit."""

from collections.abc import Sequence
from dataclasses import replace

from horkos.ledger import StoredEvent
from horkos.ledger.commands.filters import local_time
from horkos.ledger.events import encode
from horkos.output import Console, Item, JsonValue, ToneName, tone_item
from horkos.output.console import FIRST_GAP, GAP

MIN_SUMMARY = 12
"""The payload gets at least this many columns, however narrow the terminal."""


def event_data(event: StoredEvent, *, recorded_version: bool = False) -> dict[str, JsonValue]:
    """The event as --json prints it, with the version on disk too for an upcast one."""
    data: dict[str, JsonValue] = {**event.to_data(recorded_version=recorded_version)}
    return data


def _cut(text: str, room: int, ascii_only: bool) -> str:
    if len(text) <= room:
        return text
    more = "..." if ascii_only else "…"
    return text[: max(room - len(more), 0)] + more


def event_items(out: Console, events: Sequence[StoredEvent]) -> list[Item]:
    """The item lines for `events`, each payload cut to what's left of the terminal's width."""
    rows = [
        tone_item(
            ToneName.NEUTRAL,
            str(event.seq),
            local_time(event.time),
            event.type,
            event.actor,
            event.stream,
        )
        for event in events
    ]
    if not rows:
        return rows
    widths = [max(len(row.cells[i]) for row in rows) for i in range(len(rows[0].cells))]
    used = len(out.symbol(rows[0].tone)) + 1 + sum(widths) + FIRST_GAP + GAP * (len(widths) - 1)
    room = max(out.width() - used, MIN_SUMMARY)
    return [
        replace(row, title=_cut(encode(event.payload), room, out.ascii()))
        for row, event in zip(rows, events, strict=True)
    ]
