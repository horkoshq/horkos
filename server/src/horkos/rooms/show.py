"""horkos rooms show: one room's facts, and its history newest first, read from the ledger as
horkos rooms reads it (horkos.rooms.commands)."""

from datetime import datetime
from typing import Annotated

import typer

from horkos.json_data import JsonData
from horkos.ledger.commands.location import ConfigOption, LedgerOption, open_ledger
from horkos.output import Console, Item, ToneName, tone_item
from horkos.rooms.commands import RoomArgument, by_words, read_book, stamp_words, when
from horkos.rooms.describe import room_json
from horkos.rooms.events import stream_for
from horkos.rooms.history import MAX_LIMIT, room_history

TONE_AFTER = {"created": ToneName.GO, "resumed": ToneName.GO, "paused": ToneName.NEUTRAL,
              "ended": ToneName.QUIET}  # fmt: skip
"""Each event's tone: that of the status it leaves, as horkos rooms shows it. A rename is info."""
LimitOption = Annotated[
    int, typer.Option("--limit", min=1, max=MAX_LIMIT, help="How many history entries to show.")
]


def history_item(entry: dict[str, JsonData]) -> Item:
    """One entry of a room's history: its seq, when, what happened, by whom and why."""
    kind = str(entry["type"]).removeprefix("room.")
    at = datetime.fromisoformat(str(entry["at"]).replace("Z", "+00:00"))
    words = by_words(str(entry["by"]), str(entry["via"]))
    if kind == "renamed":
        words = f"from {entry['previous']} to {entry['title']}, {words}"
    if entry["reason"]:
        words += f": {entry['reason']}"
    tone = TONE_AFTER.get(kind, ToneName.INFO)
    return tone_item(tone, str(entry["seq"]), when(int(at.timestamp() * 1_000_000)), kind,
                     title=words)  # fmt: skip


def show_command(
    out: Console,
    room: RoomArgument,
    limit: LimitOption = 20,
    ledger: LedgerOption = None,
    config: ConfigOption = None,
) -> None:
    """One room's facts, and its history newest first."""
    book = read_book(out, ledger, config)
    found = book.find(room) if book is not None else None
    if found is None:
        out.fail(f"There's no room {room}.", "run horkos rooms --all to list every room, with "
                 "its id and number.", error_code="rooms.not-found")  # fmt: skip
    with open_ledger(out, ledger, config) as reader:
        page = room_history(reader, found, limit)
    if out.json_mode:
        out.json({"command": "horkos rooms show", "ok": True, "room": room_json(found),
                  "entries": list(page.entries), "cursor": page.cursor})  # fmt: skip
        return
    changed = stamp_words(found.changed)
    reason = f": {found.changed.reason}" if found.changed.reason else ""
    status = f"{found.status}, since {changed}{reason}"
    opened, revision = stamp_words(found.created), str(found.revision)
    out.facts([["Room", found.id], ["Title", found.title], ["Status", status],
               ["Opened", opened], ["Revision", revision]])  # fmt: skip
    out.heading("History, newest first")
    out.items([history_item(entry) for entry in page.entries])
    if page.cursor is not None:
        older = f"horkos ledger list --stream {stream_for(found.id)} --before {page.cursor}"
        out.summary(f"{len(page.entries)} entries shown.", older, "for older ones")
