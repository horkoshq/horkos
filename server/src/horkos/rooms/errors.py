"""RoomError: a refused room action, with what happened, the fix, its code and its HTTP status.

Each kind is made by one function here, so its words are the same in the API, the CLI and the
docs. No message holds a title, a reason or an idempotency key: they name rooms by id, so a
refusal can be logged as it is. The codes are in horkos.errors.room_codes.

    rooms.not-found          404  no room has that id or number
    rooms.ended              409  pause or resume on an ended room
    rooms.too-many-active    409  one more active room would pass rooms.max_active
    rooms.changed            412  If-Match names a revision the room has moved past
    rooms.key-reused         409  an Idempotency-Key sent again with a different request
    rooms.bad-title          422  a title breaks a text rule
    rooms.bad-reason         422  a reason breaks a text rule
    rooms.reason-required    422  rooms.reason_required lists this change, and none was given
"""

from collections.abc import Mapping

from horkos.json_data import JsonData
from horkos.rooms.model import Room

LIST_ALL = "horkos rooms --all"


class RoomError(Exception):
    """A refusal: `what` happened, the `fix`, the catalogue `code` and the HTTP `status`.
    `extra` holds facts a client can act on, such as the room's current revision."""

    def __init__(
        self,
        what: str,
        fix: str,
        code: str,
        status: int,
        extra: Mapping[str, JsonData] | None = None,
    ) -> None:
        super().__init__(what)
        self.what, self.fix, self.code, self.status = what, fix, code, status
        self.extra: dict[str, JsonData] = dict(extra or {})

    def facts(self) -> tuple[str, str, str, int, str]:
        return self.what, self.fix, self.code, self.status, repr(sorted(self.extra.items()))

    def __eq__(self, other: object) -> bool:
        """Equal when every fact is: decide is pure, and its refusals compare as values."""
        return isinstance(other, RoomError) and self.facts() == other.facts()

    def __hash__(self) -> int:
        return hash(self.facts())


def not_found(reference: str) -> RoomError:
    shown = reference if len(reference) <= 40 and reference.isprintable() else "with that name"
    return RoomError(
        f"There's no room {shown}.",
        f"use a room's id or its number: {LIST_ALL} lists every room.",
        "rooms.not-found",
        404,
    )


def ended(room: Room, verb: str) -> RoomError:
    return RoomError(
        f"{room.id} has ended, so it can't be {verb}.",
        "an ended room stays for the record. Open a new one with horkos rooms new.",
        "rooms.ended",
        409,
    )


def too_many_active(active: list[Room], max_active: int, doing: str) -> RoomError:
    ids = [room.id for room in active]
    rooms = "room is" if len(ids) == 1 else "rooms are"
    return RoomError(
        f"Can't {doing}: {len(ids)} {rooms} active already ({', '.join(ids)}), and "
        f"rooms.max_active allows {max_active}.",
        "pause or end an active room first, open the room paused, or raise rooms.max_active in "
        "horkos.yaml.",
        "rooms.too-many-active",
        409,
        {"active": list(ids), "max_active": max_active},
    )


def changed(room: Room) -> RoomError:
    return RoomError(
        f"{room.id} has changed since you read it: its revision is {room.revision} now.",
        "reload the room and decide again.",
        "rooms.changed",
        412,
        {"revision": room.revision},
    )


def key_reused(room_id: str) -> RoomError:
    return RoomError(
        f"This Idempotency-Key opened {room_id}, with a different title or status.",
        "send a new key for a new room, and reuse a key only to retry the same request.",
        "rooms.key-reused",
        409,
        {"room": room_id},
    )


def bad_text(what: str, fix: str, kind: str) -> RoomError:
    """A title or reason that broke a text rule: `kind` is title or reason."""
    return RoomError(what, fix, "rooms.bad-title" if kind == "title" else "rooms.bad-reason", 422)


def reason_required(room: Room, change: str, gerund: str) -> RoomError:
    return RoomError(
        f"{gerund} {room.id} needs a reason: rooms.reason_required lists {change}.",
        "give a reason: --reason in the CLI, or reason in the request body.",
        "rooms.reason-required",
        422,
    )
