"""horkos threads new, rename, tag, complete and reopen: each change goes through the server.

ThreadService, inside the server, is the one writer of thread events, so these never open the
ledger to write: they call the API with horkos.client, through the rooms' Session, and with no
server they stop with the client's own message and fix, exit 1. Each prints one result line and
the next step; an unchanged result says so, exit 0. A refusal by a rule exits 4; a room or
thread that isn't there, 1; a usage error, 2. new sends a fresh Idempotency-Key, so its one
retry after a failed connection can never open two threads. A reason threads.reason_required
asks for is asked for at a terminal, and otherwise refused with the fix --reason.
"""

import secrets
from typing import Annotated, Any

import typer

from horkos.output import Console, ExitCode, ask_line
from horkos.rooms.session import Session
from horkos.state.locate import ConfigOption, LedgerOption, fail
from horkos.threads.model import ALREADY, ThreadStatus
from horkos.threads.remote import done, path, room_for, target
from horkos.threads.show import ThreadArgument
from horkos.threads.where import RoomOption

IdOption = Annotated[str | None, typer.Option("--id", help="The thread's id. Without it, one is "
                     "made from the title.", show_default=False)]  # fmt: skip
TagsOption = Annotated[list[str] | None, typer.Option("--tag", help="A tag; give it again for "
                       "more.", show_default=False, metavar="<tag>")]  # fmt: skip
AddOption = Annotated[list[str] | None, typer.Option("--add", help="A tag to add.",
                      show_default=False, metavar="<tag>")]  # fmt: skip
RemoveOption = Annotated[list[str] | None, typer.Option("--remove", help="A tag to remove.",
                         show_default=False, metavar="<tag>")]  # fmt: skip
ReasonOption = Annotated[str | None, typer.Option("--reason", help="Why, for the record.",
                         show_default=False)]  # fmt: skip
TitleArgument = Annotated[str, typer.Argument(help="The title.")]


def new_command(out: Console, title: TitleArgument, room: RoomOption = None, id_: IdOption = None,
                tag: TagsOption = None, config: ConfigOption = None,
                ledger: LedgerOption = None) -> None:  # fmt: skip
    """Open a thread for one topic. Its id is made from the title unless --id gives one."""
    session = Session(out, config, ledger)
    body: dict[str, Any] = {"title": title, "tags": list(tag or ())}
    body |= {"id": id_} if id_ is not None else {}
    key = {"Idempotency-Key": secrets.token_urlsafe(32)}
    data = session.send("POST", path(room_for(session, room)), body, key, retry=True)
    found = data["thread"]
    done(
        session,
        data,
        f"Opened {found['ref']}, {found['title']}.",
        f'horkos post --room {found["room"]} --thread {found["id"]} "<text>"',
        "to post in it",
    )


def rename_command(out: Console, thread: ThreadArgument, title: TitleArgument,
                   room: RoomOption = None, config: ConfigOption = None,
                   ledger: LedgerOption = None) -> None:  # fmt: skip
    """Give a thread a new title, open or completed."""
    session = Session(out, config, ledger)
    data = session.send("PATCH", path(*target(session, thread, room)), {"title": title})
    found = data["thread"]
    line = f"Renamed {found['ref']} to {found['title']}." if data["changed"] else \
        f"{found['ref']} has that title already."  # fmt: skip
    done(session, data, line)


def tag_command(out: Console, thread: ThreadArgument, add: AddOption = None,
                remove: RemoveOption = None, room: RoomOption = None,
                config: ConfigOption = None, ledger: LedgerOption = None) -> None:  # fmt: skip
    """Add tags to a thread and take tags off it, in one change."""
    added, removed = list(add or ()), list(remove or ())
    if not added and not removed:
        raise typer.BadParameter("give a tag to add with --add, or one to remove with --remove.")
    if both := sorted(set(added) & set(removed)):
        raise typer.BadParameter(f"{', '.join(both)} can't be both added and removed.")
    session = Session(out, config, ledger)
    body = {"add": added, "remove": removed}
    data = session.send("POST", path(*target(session, thread, room), "tags"), body)
    found = data["thread"]
    tags = ", ".join(found["tags"]) or "no tags"
    line = f"Retagged {found['ref']}: {tags}." if data["changed"] else \
        f"{found['ref']} has those tags already."  # fmt: skip
    done(session, data, line)


def change(out: Console, kind: str, reference: str, room: str | None, reason: str | None,
           config: ConfigOption, ledger: LedgerOption) -> None:  # fmt: skip
    """Complete or reopen a thread, asking for a reason threads.reason_required lists."""
    session = Session(out, config, ledger)
    room_id, thread_id = target(session, reference, room)
    required = session.loaded is not None and kind in session.loaded.config.threads.reason_required
    if reason is None and required:
        reason = _reason(session, f"{room_id}/{thread_id}", kind)
    data = session.send(
        "POST", path(room_id, thread_id, kind), {"reason": reason} if reason else {}
    )
    found = data["thread"]
    if not data["changed"]:
        done(session, data, ALREADY[ThreadStatus(found["status"])].format(found["ref"]))
    elif kind == "complete":
        done(session, data, f"Completed {found['ref']}.", f"horkos threads reopen {found['ref']}",
             "to reopen it")  # fmt: skip
    else:
        done(session, data, f"Reopened {found['ref']}.", f'horkos post --room {found["room"]} '
             f'--thread {found["id"]} "<text>"', "to post in it")  # fmt: skip


def _reason(session: Session, ref: str, kind: str) -> str:
    """A reason typed at the terminal, or the command ends: threads.reason_required lists it."""
    verb = {"complete": "completing", "reopen": "reopening"}[kind]
    answer = None if session.out.json_mode else ask_line(session.out, f"Why are you {verb} {ref}?")
    if not answer:
        fail(session.out, f"{verb.capitalize()} {ref} needs a reason: threads.reason_required "
             f"lists {kind}.", 'give one with --reason, such as --reason "Shipped in 2.4".',
             ExitCode.REFUSED, error_code="threads.reason-required")  # fmt: skip
    return answer


def complete_command(out: Console, thread: ThreadArgument, room: RoomOption = None,
                     reason: ReasonOption = None, config: ConfigOption = None,
                     ledger: LedgerOption = None) -> None:  # fmt: skip
    """Complete a thread whose topic is done: it's kept, and takes no message until reopened."""
    change(out, "complete", thread, room, reason, config, ledger)


def reopen_command(out: Console, thread: ThreadArgument, room: RoomOption = None,
                   reason: ReasonOption = None, config: ConfigOption = None,
                   ledger: LedgerOption = None) -> None:  # fmt: skip
    """Reopen a completed thread, if threads.max_open allows one more."""
    change(out, "reopen", thread, room, reason, config, ledger)
