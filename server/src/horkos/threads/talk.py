"""horkos post and horkos read: say something in a thread, and read back what was said.

post goes through the server, as every change does. Its text is TEXT, or standard input when TEXT
is - or left out and standard input isn't a terminal, so `printf '...' | horkos post` works. It
sends a fresh Idempotency-Key and retries once after a failed connection, so it never posts twice.
--thread defaults to main, and --room to the only active room. --file, given once per file,
attaches files: each is checked here, then uploaded, and only then is the message posted, once,
so a message never carries some of the files asked for (horkos.threads.attach).

read reads the ledger, with or without the server. It prints a page oldest to newest: each
message's header line (its id, who posted it and when, in local time), then its text indented by
two spaces, then a line for each file it attaches, all made safe for the terminal
(horkos.threads.printing). Above the page, it gives the --before that reads the page before. With
--json, each message holds its files as the API shows them.
"""

import secrets
import sys
from contextlib import nullcontext
from typing import Annotated, Any, cast

import typer

from horkos.ledger.commands.location import ConfigOption, LedgerOption, open_ledger
from horkos.output import Console, ToneName, tone_item
from horkos.output.terminal import is_tty
from horkos.rooms.commands import by_words, when
from horkos.rooms.session import Session
from horkos.threads.attach import attached_words, checked, upload_all, within_limits
from horkos.threads.describe import message_id, message_json
from horkos.threads.messages import MAX_LIMIT, MessagePage, message_page, message_seq
from horkos.threads.printing import print_files, print_text
from horkos.threads.remote import path, room_for
from horkos.threads.where import RoomOption, read_books, read_room, read_thread, split

TextArgument = Annotated[str | None, typer.Argument(help="The message, in Markdown. - or nothing "
                         "reads it from standard input.", show_default=False)]  # fmt: skip
ThreadOption = Annotated[str, typer.Option("--thread", help="The thread: its id, or "
                         "R-2/checkout-api. main by default.")]  # fmt: skip
LimitOption = Annotated[int, typer.Option("--limit", min=1, max=MAX_LIMIT,
                        help="How many messages to show.")]  # fmt: skip
BEFORE = "Show messages before this one: its id, such as M-1042, or its number."
BeforeOption = Annotated[str | None, typer.Option("--before", help=BEFORE, show_default=False)]
FILE = ("Attach this file; give --file again for each file. Every file is uploaded first, then "
        "the message is posted once: if one fails, nothing is posted.")  # fmt: skip
FileOption = Annotated[list[str] | None, typer.Option("--file", help=FILE, show_default=False,
                       metavar="<path>")]  # fmt: skip


def post_command(out: Console, text: TextArgument = None, room: RoomOption = None,
                 thread: ThreadOption = "main", file: FileOption = None,
                 config: ConfigOption = None, ledger: LedgerOption = None) -> None:  # fmt: skip
    """Post a message to a thread: permanent, numbered by the ledger, never edited."""
    if text == "-" or (text is None and not is_tty(sys.stdin)):
        text = sys.stdin.read()
    elif text is None:
        raise typer.BadParameter("give the message as TEXT, or pipe it in on standard input.")
    body: dict[str, Any] = {"text": text}
    with checked(file or []) as files:
        session = Session(out, config, ledger)
        within_limits(session, files)
        named, thread_id = split(thread)
        room_id = room_for(session, room, named)
        if files:
            body["files"] = [each["id"] for each in upload_all(session, room_id, files)]
    key = {"Idempotency-Key": secrets.token_urlsafe(32)}
    route = path(room_id, thread_id, "messages")
    message = session.send("POST", route, body, key, retry=True)["message"]
    ref = f"{message['room']}/{message['thread']}"
    line = f"Posted {message['id']} to {ref}{attached_words(message.get('files', []))}."
    if out.json_mode:
        out.json({"command": "horkos post", "ok": True, "message": message, "summary": line})
        return
    out.summary(line, f"horkos read --room {message['room']} --thread {message['thread']}",
                "to read the thread")  # fmt: skip


def read_command(out: Console, room: RoomOption = None, thread: ThreadOption = "main",
                 limit: LimitOption = 20, before: BeforeOption = None,
                 ledger: LedgerOption = None, config: ConfigOption = None) -> None:  # fmt: skip
    """Read a thread's messages, a page at a time, oldest to newest."""
    books = read_books(out, ledger, config)
    named, thread_id = split(thread)
    found = read_thread(out, books, read_room(out, books, room, named), thread_id)
    prefix = books.settings.messages.id_prefix
    seq = message_seq(before, prefix) if before is not None else None
    if before is not None and seq is None:
        raise typer.BadParameter(f"--before takes a message id, such as {prefix}-1042, or its "
                                 "number.")  # fmt: skip
    with open_ledger(out, ledger, config) if books.ledger.is_file() else nullcontext() as reader:
        page = message_page(reader, found, limit, seq) if reader else MessagePage((), None)
    command = f"horkos read --room {found.room} --thread {found.id}"
    older = f"{command} --before {message_id(prefix, page.cursor)}" if page.cursor else None
    if out.json_mode:
        out.json({"command": "horkos read", "ok": True, "thread": found.ref,
                  "messages": [message_json(each, prefix, books.files)
                               for each in reversed(page.messages)],
                  "before": message_id(prefix, page.cursor) if page.cursor else None})  # fmt: skip
        return
    if not page.messages:
        empty = f"No messages before {before} in {found.ref}." if before else \
            f"No messages in {found.ref} yet."  # fmt: skip
        out.summary(empty, f'horkos post --room {found.room} --thread {found.id} "<text>"',
                    "to post one")  # fmt: skip
        return
    if older is not None:
        out.summary(f"Older messages in {found.ref}.", older, "to read them")
    width = max(len(message_id(prefix, each.seq)) for each in page.messages)
    for each in reversed(page.messages):
        who = by_words(each.actor, str(each.payload.get("via")))
        shown = message_id(prefix, each.seq).ljust(width)  # Each header alone, aligned as one.
        out.items([tone_item(ToneName.NEUTRAL, shown, when(each.time), title=who)])
        print_text(out, str(each.payload.get("text")))
        print_files(out, cast(list[int], each.payload.get("files", [])), books.files)
    count = len(page.messages)
    out.summary(f"{count} message{'' if count == 1 else 's'} in {found.ref}, oldest first.")
