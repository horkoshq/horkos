"""horkos rooms and horkos rooms show: the rooms, read from the ledger.

Both open the ledger read-only, found the way horkos ledger finds it, and rebuild the book with
the same loader the server uses (horkos.rooms.replay), so they work whether or not the server
runs, and show exactly what it would. They never write. The changes, which go through the
server, are in horkos.rooms.changes.
"""

from datetime import UTC, datetime
from typing import Annotated

import typer

from horkos.ledger.commands.location import ConfigOption, LedgerOption, ledger_path, open_ledger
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
from horkos.rooms.describe import STATUS_TONES, ordered, room_json
from horkos.rooms.events import ReplayError
from horkos.rooms.model import Room, RoomBook, Stamp, Status
from horkos.rooms.replay import load_book

rooms_app = new_app(
    "rooms",
    "List the rooms, show one with its history, and open, rename, pause, resume or end one. A "
    "room is one stretch of work between you and your agents.",
)
AllOption = Annotated[bool, typer.Option("--all", help="Show ended rooms too.")]
RoomArgument = Annotated[
    str, typer.Argument(help="The room: its id, such as R-3, in any case, or its number.")
]


def when(micros: int) -> str:
    """A ledger time in this machine's local time: 14 Dec 2026 17:40."""
    moment = datetime.fromtimestamp(micros / 1_000_000, UTC).astimezone()
    return f"{moment.day} {moment:%b %Y %H:%M}"


def by_words(by: str, via: str) -> str:
    """Who and how: by dana (token). When both are the same, such as horkos for what the server
    does itself, once: by horkos."""
    return f"by {by}" if by == via else f"by {by} ({via})"


def stamp_words(stamp: Stamp) -> str:
    """When, by whom and how: 14 Dec 2026 17:40, by dana (token), or by horkos."""
    return f"{when(stamp.at)}, {by_words(stamp.by, stamp.via)}"


def read_book(out: Console, ledger: LedgerOption, config: ConfigOption) -> RoomBook | None:
    """The rooms in the project's ledger, or None when there's no ledger yet."""
    if not ledger_path(out, ledger, config).is_file():
        return None
    with open_ledger(out, ledger, config) as reader:
        try:
            return load_book(reader)
        except ReplayError as error:
            out.fail(error.what, error.fix, error_code=error.code)


@rooms_app.callback(invoke_without_command=True)
def rooms_command(
    ctx: typer.Context,
    all_rooms: AllOption = False,
    ledger: LedgerOption = None,
    config: ConfigOption = None,
    color: ColorOption = None,
    ascii_flag: AsciiOption = False,
    json_flag: JsonOption = False,
    quiet: QuietOption = False,
) -> None:
    """List the active and paused rooms, active first; --all adds the ended ones."""
    settings = merge_settings(stored_settings(ctx), color, ascii_flag, json_flag, quiet)
    store_settings(ctx, settings)
    if ctx.invoked_subcommand is None:
        list_rooms(Console(settings, command="rooms"), all_rooms, ledger, config)


def room_item(room: Room) -> Item:
    item = tone_item(STATUS_TONES[room.status], str(room.status), room.id, title=room.title)
    since = f"since {stamp_words(room.changed)}"
    return Item(item.tone, item.cells, item.title, (since,), data=item.data)


def list_rooms(out: Console, all_rooms: bool, ledger: LedgerOption, config: ConfigOption) -> None:
    book = read_book(out, ledger, config)
    counts = book.counts() if book is not None else {str(each): 0 for each in Status}
    shown = (Status.ACTIVE, Status.PAUSED) + ((Status.ENDED,) if all_rooms else ())
    rooms = ordered(book, shown) if book is not None else []
    hidden = 0 if all_rooms else counts["ended"]
    if out.json_mode:
        out.json({"command": "horkos rooms", "ok": True, "rooms": [room_json(r) for r in rooms],
                  "counts": counts, "hidden": hidden})  # fmt: skip
        return
    out.items([room_item(room) for room in rooms])
    if not rooms and not hidden:
        out.summary("No rooms yet.", "horkos rooms new", "to open one")
        return
    parts = [f"{counts['active']} active", f"{counts['paused']} paused"]
    parts += [f"{counts['ended']} ended"] if all_rooms else []
    total = len(rooms)
    line = f"{total} room{'' if total == 1 else 's'}: {', '.join(parts)}."
    if hidden:
        line += f" {hidden} ended room{' is' if hidden == 1 else 's are'} hidden."
        out.summary(line, "horkos rooms --all", f"to show {'it' if hidden == 1 else 'them'}")
        return
    out.summary(line)
