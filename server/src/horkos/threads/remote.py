"""What the commands that change threads or post share: the room a change is for, the API paths,
and the one result line, through the rooms' Session (horkos.rooms.session)."""

from typing import Any
from urllib.parse import quote

from horkos.rooms.session import Session
from horkos.threads.where import split, which_room


def room_for(session: Session, given: str | None, named: str | None = None) -> str:
    """The room a change is for: the thread's, --room's, or the server's only active room."""
    if given is None and named is None:
        rooms = session.send("GET", "/api/rooms?status=active")["rooms"]
        ids = [room["id"] for room in sorted(rooms, key=lambda room: room["number"])]
        return which_room(session.out, None, None, ids)
    return which_room(session.out, given, named, [])


def path(room: str, thread: str = "", action: str = "") -> str:
    """The API path of a room's threads, one thread, or an action on it."""
    found = f"/api/rooms/{quote(room, safe='')}/threads"
    found += f"/{quote(thread, safe='')}" if thread else ""
    return found + (f"/{action}" if action else "")


def done(session: Session, data: dict[str, Any], line: str, command: str = "",
         purpose: str = "") -> None:  # fmt: skip
    if session.out.json_mode:
        session.out.json({"command": f"horkos {session.out.command}", "ok": True,
                          "changed": data.get("changed", True), "thread": data["thread"],
                          "summary": line})  # fmt: skip
    else:
        session.out.summary(line, command, purpose)


def target(session: Session, reference: str, room: str | None) -> tuple[str, str]:
    """The room and thread a change names: R-2/checkout-api, or checkout-api and --room."""
    named, thread = split(reference)
    return room_for(session, room, named), thread
