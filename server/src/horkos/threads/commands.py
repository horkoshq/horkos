"""horkos threads: a room's threads, read from the ledger.

It opens the ledger read-only and rebuilds the rooms and threads with the loaders the server uses
(horkos.threads.where), so it works whether or not the server runs, and shows exactly what it
would hold. Without --all it lists main and the open threads; --all adds the completed ones.
--tag, repeatable, keeps the threads that carry every tag given. Each thread shows its newest
message, read from the ledger. horkos threads show is in horkos.threads.show; the changes, which
go through the server, are in horkos.threads.changes.
"""

from contextlib import nullcontext
from typing import Annotated

import typer

from horkos.ledger import LedgerReader, StoredEvent
from horkos.ledger.commands.location import ConfigOption, LedgerOption, open_ledger
from horkos.output import (
    AsciiOption,
    ColorOption,
    Console,
    Item,
    JsonOption,
    QuietOption,
    merge_settings,
    new_app,
    store_settings,
    tone_item,
)
from horkos.output.commands import stored_settings
from horkos.rooms.commands import when
from horkos.threads.decision import main_title
from horkos.threads.describe import message_id, ordered, thread_json, tone
from horkos.threads.messages import newest_message
from horkos.threads.model import Thread, ThreadStatus, main_of
from horkos.threads.where import RoomOption, read_books, read_room

threads_app = new_app(
    "threads",
    "List a room's threads, show one with its history, and open, rename, tag, complete or "
    "reopen one. A thread is a conversation inside a room; every room has main.",
)
AllOption = Annotated[bool, typer.Option("--all", help="Show completed threads too.")]
TAG_HELP = "Keep the threads with this tag; give it again for threads with every tag."
TagOption = Annotated[
    list[str] | None, typer.Option("--tag", help=TAG_HELP, show_default=False, metavar="<tag>")
]
type Listed = list[tuple[Thread, StoredEvent | None]]


@threads_app.callback(invoke_without_command=True)
def threads_command(ctx: typer.Context, room: RoomOption = None, all_threads: AllOption = False,
                    tag: TagOption = None, ledger: LedgerOption = None, config: ConfigOption = None,
                    color: ColorOption = None, ascii_flag: AsciiOption = False,
                    json_flag: JsonOption = False, quiet: QuietOption = False) -> None:  # fmt: skip
    """List main and a room's open threads, the latest activity first; --all adds completed
    ones. --room defaults to the only active room."""
    settings = merge_settings(stored_settings(ctx), color, ascii_flag, json_flag, quiet)
    store_settings(ctx, settings)
    if ctx.invoked_subcommand is None:
        list_threads(Console(settings, command="threads"), room, all_threads, tuple(tag or ()),
                     ledger, config)  # fmt: skip


def newest(reader: LedgerReader | None, threads: list[Thread]) -> Listed:
    return ordered((t, newest_message(reader, t) if reader else None) for t in threads)


def thread_item(thread: Thread, last: StoredEvent | None, prefix: str) -> Item:
    item = tone_item(tone(thread), str(thread.status), thread.id, title=thread.title)
    details = [f"tags: {', '.join(thread.tags)}"] if thread.tags else []
    if last is None:
        details.append("no messages yet")
    else:
        details.append(f"last {message_id(prefix, last.seq)}, {when(last.time)}, by {last.actor}")
    return Item(item.tone, item.cells, item.title, tuple(details), data=item.data)


def list_threads(out: Console, room: str | None, all_threads: bool, tags: tuple[str, ...],
                 ledger: LedgerOption, config: ConfigOption) -> None:  # fmt: skip
    books = read_books(out, ledger, config)
    found = read_room(out, books, room)
    every = [main_of(found, main_title(books.settings)), *books.threads.in_room(found.id)]
    counts = {str(s): sum(t.status is s for t in every) for s in ThreadStatus}
    shown = [t for t in every if (all_threads or t.status is ThreadStatus.OPEN)
             and set(tags) <= set(t.tags)]  # fmt: skip
    hidden = 0 if all_threads else counts["completed"]
    with open_ledger(out, ledger, config) if books.ledger.is_file() else nullcontext() as reader:
        listed = newest(reader, shown)
    prefix = books.settings.messages.id_prefix
    if out.json_mode:
        out.json({"command": "horkos threads", "ok": True, "room": found.id,
                  "threads": [thread_json(t, last, prefix) for t, last in listed],
                  "counts": counts, "hidden": hidden})  # fmt: skip
        return
    out.items([thread_item(t, last, prefix) for t, last in listed])
    line = f"{len(listed)} thread{'' if len(listed) == 1 else 's'} in {found.id}: "
    line += f"{counts['open']} open, {counts['completed']} completed."
    if hidden:
        out.summary(line, f"horkos threads --room {found.id} --all", "to show completed ones")
    else:
        out.summary(line, f'horkos threads new "<title>" --room {found.id}', "to open one")
