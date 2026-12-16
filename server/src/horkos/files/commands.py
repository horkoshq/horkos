"""Every file job has a command: attach files as you post, see what a room holds, and check that
every recorded file is still whole, all printed safely and in JSON too.

    horkos post --file shot.png "..."   attach files to a message (horkos.threads.attach)
    horkos files                        a room's files, newest first, and its usage (here)
    horkos files check                  every recorded file against the store (check_command.py)

horkos files reads the ledger, with or without the server, as horkos read does: the rooms and the
file book rebuilt read-only (horkos.threads.where.read_books), never the file store, which it
never opens. --room defaults to the only active room. It lists a page newest first, --limit at a
time, with the --before that shows the page before above it. Each line gives a file's id, its name
made safe (horkos.threads.printing.shown), its size in plain units, its kind, and who uploaded it
and when, in local time. The footer gives the room's usage against files.room_quota_bytes,
counting each distinct file once, as the quota does. Downloading from the CLI isn't built: GET
/api/files/{file}/content downloads a file.
"""

from typing import Annotated

import typer

from horkos.files.describe import file_json, file_seq, size_words
from horkos.files.model import FileRecord
from horkos.ledger.commands.location import ConfigOption, LedgerOption
from horkos.output import (
    AsciiOption,
    ColorOption,
    Console,
    Item,
    JsonOption,
    QuietOption,
    ToneName,
    merge_settings,
    new_app,
    store_settings,
    tone_item,
)
from horkos.output.commands import stored_settings
from horkos.rooms.commands import by_words, when
from horkos.threads.printing import shown
from horkos.threads.where import RoomOption, read_books, read_room

MAX_LIMIT = 200
files_app = new_app(
    "files",
    "List a room's files, newest first: each one's id, name, size, kind, and who uploaded it and "
    "when. The last line gives the room's usage against files.room_quota_bytes, each distinct "
    "file counted once. Read from the ledger, with or without the server; --room defaults to the "
    "only active room. Example: horkos files --room R-2 --limit 50, then --before F-1042 for the "
    "page before. horkos files check checks every recorded file against the store. Attach a "
    'file with horkos post --file <path> "<text>"; download one with GET '
    "/api/files/{file}/content.",
)
LimitOption = Annotated[int, typer.Option("--limit", min=1, max=MAX_LIMIT,
                        help="How many files to show.")]  # fmt: skip
BeforeOption = Annotated[str | None, typer.Option(
    "--before", help="Show files older than this one: its id, such as F-1042, or its number.",
    show_default=False)]  # fmt: skip


@files_app.callback(invoke_without_command=True)
def files_command(ctx: typer.Context, room: RoomOption = None, limit: LimitOption = 20,
                  before: BeforeOption = None, ledger: LedgerOption = None,
                  config: ConfigOption = None, color: ColorOption = None,
                  ascii_flag: AsciiOption = False, json_flag: JsonOption = False,
                  quiet: QuietOption = False) -> None:  # fmt: skip
    """horkos files lists a room's files; files_app's help, above, says what it shows."""
    settings = merge_settings(stored_settings(ctx), color, ascii_flag, json_flag, quiet)
    store_settings(ctx, settings)
    if ctx.invoked_subcommand is None:
        list_files(Console(settings, command="files"), room, limit, before, ledger, config)


def file_item(record: FileRecord) -> Item:
    return tone_item(
        ToneName.NEUTRAL,
        record.id,
        shown(record.name),
        size_words(record.size),
        record.kind,
        title=f"{by_words(record.by, record.via)}, {when(record.at)}",
    )


def list_files(out: Console, room: str | None, limit: int, before: str | None,
               ledger: LedgerOption, config: ConfigOption) -> None:  # fmt: skip
    books = read_books(out, ledger, config)
    found = read_room(out, books, room)
    prefix = books.files.prefix
    every = books.files.in_room(found.id)
    if before is not None:
        if (seq := file_seq(before, prefix)) is None:
            raise typer.BadParameter(f"--before takes a file id, such as {prefix}-1042, or its "
                                     "number.")  # fmt: skip
        every = [each for each in every if each.seq < seq]
    page = every[:limit]
    cursor = page[-1].id if len(every) > limit else None
    usage, quota = books.files.usage(found.id), books.files_section.room_quota_bytes
    if out.json_mode:
        out.json({"command": "horkos files", "ok": True, "room": found.id,
                  "files": [file_json(each) for each in page],
                  "usage": {"bytes": usage, "quota": quota}, "before": cursor})  # fmt: skip
        return
    if not page:
        empty = f"No files before {shown(before)} in {found.id}." if before else \
            f"{found.id} has no files yet."  # fmt: skip
        out.summary(empty, 'horkos post --file <path> "<text>"', "to add one")
        return
    if cursor is not None:
        out.summary(f"Older files in {found.id}.", f"horkos files --room {found.id} --before "
                    f"{cursor}", "to see them")  # fmt: skip
    out.items([file_item(each) for each in page])
    held = len({each.sha256 for each in books.files.in_room(found.id)})
    share = usage / quota * 100  # files.room_quota_bytes is 1 MiB at least: never 0.
    out.summary(f"{found.id} holds {held} file{'' if held == 1 else 's'}, {size_words(usage)} of "
                f"its {size_words(quota)} quota ({share:.1f}%).")  # fmt: skip
