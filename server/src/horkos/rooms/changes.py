"""horkos rooms new, rename, pause, resume and end: each change goes through the running server.

There's one writer of room events, RoomService, inside the server, so these never open the
ledger to write: they call the API with horkos.client, and with no server they stop with the
client's own message and fix, exit 1. Each prints one result line and the next step; an
unchanged result says so, exit 0. A refusal by a rule (an ended room, too many active, a missing
reason, a changed room) exits 4; a room that isn't there, 1.

new sends a fresh random Idempotency-Key on each run, so its own retry, once, after a connection
that failed or timed out, can never open two rooms. A reason rooms.reason_required asks for is
asked for when standard input is a terminal, and otherwise refused with the fix --reason. end asks
for confirmation, since an ended room can't be resumed; --yes answers for scripts.
"""

import secrets
from typing import Annotated, Any

import typer

from horkos.config import LoadedConfig
from horkos.output import Console, ExitCode, YesOption, ask, ask_line
from horkos.rooms.actions import CHANGES
from horkos.rooms.model import ALREADY, Status
from horkos.rooms.session import Session, path
from horkos.state.locate import ConfigOption, LedgerOption, fail

NEXT = {
    "pause": ("horkos rooms resume {}", "to resume it"),
    "resume": ("horkos rooms pause {}", "to pause it"),
    "end": ("horkos rooms show {}", "to read its history"),
}
TitleOption = Annotated[str | None, typer.Option("--title", help="The room's title. Without it, "
                        "rooms.default_title.", show_default=False)]  # fmt: skip
PausedOption = Annotated[bool, typer.Option("--paused", help="Open it paused, so it doesn't "
                         "count against rooms.max_active.")]  # fmt: skip
ReasonOption = Annotated[str | None, typer.Option("--reason", help="Why, for the record.",
                         show_default=False)]  # fmt: skip
RoomArgument = Annotated[str, typer.Argument(help="The room: its id, in any case, or its number.")]
TitleArgument = Annotated[str, typer.Argument(help="The new title.")]


def new_command(out: Console, title: TitleOption = None, paused: PausedOption = False,
                config: ConfigOption = None, ledger: LedgerOption = None) -> None:  # fmt: skip
    """Open a room: active, or paused with --paused."""
    session = Session(out, config, ledger)
    body: dict[str, Any] = {"paused": paused} | ({"title": title} if title is not None else {})
    key = {"Idempotency-Key": secrets.token_urlsafe(32)}
    data = session.send("POST", "/api/rooms", body, key, retry=True)
    found = data["room"]
    line = f"Opened {found['id']}, {found['title']}, {found['status']}."
    if paused:
        session.done(data, line, f"horkos rooms resume {found['id']}", "to make it active")
    else:
        session.done(data, line, "horkos rooms", "to see every room")


def rename_command(out: Console, reference: RoomArgument, title: TitleArgument,
                   config: ConfigOption = None, ledger: LedgerOption = None) -> None:  # fmt: skip
    """Give a room a new title. An ended room can be renamed too."""
    session = Session(out, config, ledger)
    data = session.send("PATCH", path(reference), {"title": title})
    found = data["room"]
    if data["changed"]:
        session.done(data, f"Renamed {found['id']} to {found['title']}.")
    else:
        session.done(data, f"{found['id']} has that title already.")


def change(out: Console, kind: str, reference: str, reason: str | None, yes: bool,
           config: ConfigOption, ledger: LedgerOption) -> None:  # fmt: skip
    """Pause, resume or end a room, asking for a required reason and, to end it, a yes."""
    session, action = Session(out, config, ledger), CHANGES[kind]
    found = session.send("GET", path(reference))["room"]
    moving = found["status"] != str(action.after) and found["status"] != "ended"
    if moving and reason is None and _required(session.loaded, kind):
        reason = _reason(session, found["id"], kind)
    if kind == "end" and found["status"] != "ended" and not yes:
        ask(out, {"command": f"horkos rooms {kind}"}, f"End {found['id']}, {found['title']}? An "
            "ended room can't be resumed or paused again.", "Nothing was changed.")  # fmt: skip
    data = session.send("POST", path(found["id"], kind), {"reason": reason} if reason else {})
    now = data["room"]
    if not data["changed"]:
        session.done(data, ALREADY[Status(now["status"])].format(now["id"]))
        return
    command, purpose = NEXT[kind]
    session.done(data, f"{action.verb.capitalize()} {now['id']}, {now['title']}.",
                 command.format(now["id"]), purpose)  # fmt: skip


def _required(loaded: LoadedConfig | None, kind: str) -> bool:
    return loaded is not None and kind in loaded.config.rooms.reason_required


def _reason(session: Session, room_id: str, kind: str) -> str:
    """A reason typed at the terminal, or the command ends: rooms.reason_required lists it."""
    verb = {"pause": "pausing", "resume": "resuming", "end": "ending"}[kind]
    answer = None if session.out.json_mode else ask_line(session.out, f"Why are you {verb} "
                                                         f"{room_id}?")  # fmt: skip
    if not answer:
        fail(session.out, f"{verb.capitalize()} {room_id} needs a reason: rooms.reason_required "
             f"lists {kind}.", 'give one with --reason, such as --reason "Shipped in 2.4".',
             ExitCode.REFUSED, error_code="rooms.reason-required")  # fmt: skip
    return answer


def pause_command(out: Console, reference: RoomArgument, reason: ReasonOption = None,
                  config: ConfigOption = None, ledger: LedgerOption = None) -> None:  # fmt: skip
    """Pause a room: nothing runs in it until you resume it, and everything is kept."""
    change(out, "pause", reference, reason, False, config, ledger)


def resume_command(out: Console, reference: RoomArgument, reason: ReasonOption = None,
                   config: ConfigOption = None, ledger: LedgerOption = None) -> None:  # fmt: skip
    """Make a paused room active again, if rooms.max_active allows one more."""
    change(out, "resume", reference, reason, False, config, ledger)


def end_command(out: Console, reference: RoomArgument, reason: ReasonOption = None,
                yes: YesOption = False, config: ConfigOption = None,
                ledger: LedgerOption = None) -> None:  # fmt: skip
    """End a room for good: it stays for the record, and can't be resumed."""
    change(out, "end", reference, reason, yes, config, ledger)
