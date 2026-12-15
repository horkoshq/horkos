"""horkos threads show: one thread's facts, and its lifecycle history newest first, read from the
ledger as horkos threads reads it (horkos.threads.commands). Its messages are horkos read's."""

from datetime import datetime
from typing import Annotated

import typer

from horkos.json_data import JsonData
from horkos.ledger.commands.location import ConfigOption, LedgerOption, open_ledger
from horkos.output import Console, Item, ToneName, tone_item
from horkos.rooms.commands import by_words, stamp_words, when
from horkos.rooms.history import MAX_LIMIT
from horkos.threads.describe import message_id, thread_json
from horkos.threads.events import thread_stream
from horkos.threads.history import thread_history
from horkos.threads.messages import newest_message
from horkos.threads.where import RoomOption, read_books, read_room, read_thread, split

TONE_AFTER = {"opened": ToneName.GO, "reopened": ToneName.GO, "completed": ToneName.QUIET}
"""Each event's tone: that of the status it leaves, as horkos threads shows it. Others are info."""
ThreadArgument = Annotated[str, typer.Argument(help="The thread: R-2/checkout-api, or its id "
                           "with --room. main is every room's own.")]  # fmt: skip
LimitOption = Annotated[
    int, typer.Option("--limit", min=1, max=MAX_LIMIT, help="How many history entries to show.")
]


def history_item(entry: dict[str, JsonData]) -> Item:
    """One entry of a thread's history: its seq, when, what happened, by whom and why."""
    kind = str(entry["type"]).removeprefix("thread.")
    at = datetime.fromisoformat(str(entry["at"]).replace("Z", "+00:00"))
    words = by_words(str(entry["by"]), str(entry["via"]))
    if kind == "renamed":
        words = f"from {entry['previous']} to {entry['title']}, {words}"
    elif kind == "tagged":
        tags = entry["tags"]
        listed = ", ".join(map(str, tags)) if isinstance(tags, list) else ""
        words = f"to {listed or 'no tags'}, {words}"
    elif kind == "opened":
        words = f"as {entry['title']}, {words}"
    if entry["reason"]:
        words += f": {entry['reason']}"
    tone = TONE_AFTER.get(kind, ToneName.INFO)
    return tone_item(tone, str(entry["seq"]), when(int(at.timestamp() * 1_000_000)), kind,
                     title=words)  # fmt: skip


def show_command(out: Console, thread: ThreadArgument, room: RoomOption = None,
                 limit: LimitOption = 20, ledger: LedgerOption = None,
                 config: ConfigOption = None) -> None:  # fmt: skip
    """One thread's facts, and its lifecycle history newest first."""
    books = read_books(out, ledger, config)
    named, thread_id = split(thread)
    found = read_thread(out, books, read_room(out, books, room, named), thread_id)
    with open_ledger(out, ledger, config) as reader:
        page = thread_history(reader, found, limit)
        last = newest_message(reader, found)
    prefix = books.settings.messages.id_prefix
    if out.json_mode:
        out.json({"command": "horkos threads show", "ok": True,
                  "thread": thread_json(found, last, prefix), "entries": list(page.entries),
                  "cursor": page.cursor})  # fmt: skip
        return
    reason = f": {found.changed.reason}" if found.changed.reason else ""
    status = f"{found.status}, since {stamp_words(found.changed)}{reason}"
    newest = "none yet"
    if last is not None:
        who = by_words(last.actor, str(last.payload.get("via")))
        newest = f"{message_id(prefix, last.seq)}, {when(last.time)}, {who}"
    out.facts([["Thread", found.ref], ["Title", found.title], ["Status", status],
               ["Tags", ", ".join(found.tags) or "none"], ["Opened", stamp_words(found.created)],
               ["Revision", str(found.revision)], ["Last message", newest]])  # fmt: skip
    if found.main:
        out.summary("main is the room's own conversation: it has no history of its own.",
                    f"horkos read --room {found.room}", "to read it")  # fmt: skip
        return
    out.heading("History, newest first")
    out.items([history_item(entry) for entry in page.entries])
    if page.cursor is not None:
        older = f"horkos ledger list --stream {thread_stream(found.room, found.id)} --before "
        out.summary(f"{len(page.entries)} entries shown.", older + str(page.cursor),
                    "for older ones")  # fmt: skip
