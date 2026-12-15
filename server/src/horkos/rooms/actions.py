"""The actions on rooms: Create, Rename, Pause, Resume and End, each a frozen request.

An action holds what was asked, as it was asked: its text is cleaned by decide, which refuses
text that breaks a rule. Every one says who asks (`by`) and how they signed in (`via`).

- `room` is a reference as a person typed it: R-3, r-3 or 3.
- `if_match` is None when no If-Match was sent. Otherwise it's the revisions the request accepts,
  from its strong entity tags; If-Match: * is sent as None, since any current room matches it.
- `key` on Create is the ledger key that makes it retry-safe: rooms.create:<Idempotency-Key>, or
  rooms.first-room for the room the server opens itself.
"""

from dataclasses import dataclass
from typing import ClassVar

from horkos.rooms.model import Status

HORKOS = "horkos"
"""`by` and `via` for what the server does itself."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Action:
    by: str
    via: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Create(Action):
    """Open a room: active, or paused when asked. With no title, rooms.default_title."""

    title: str | None = None
    paused: bool = False
    key: str | None = None

    @property
    def status(self) -> Status:
        return Status.PAUSED if self.paused else Status.ACTIVE


@dataclass(frozen=True, slots=True, kw_only=True)
class OnRoom(Action):
    """An action on one room."""

    room: str
    if_match: tuple[int, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Rename(OnRoom):
    """Change a room's title. Allowed from every status, so an ended room's record can carry a
    better name."""

    title: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Change(OnRoom):
    """A change of status, with an optional reason. `name` is how rooms.reason_required lists
    it; `verb` and `gerund` are for messages, and `verb` names its event: room.paused."""

    reason: str | None = None
    name: ClassVar[str]
    verb: ClassVar[str]
    gerund: ClassVar[str]
    after: ClassVar[Status]


@dataclass(frozen=True, slots=True, kw_only=True)
class Pause(Change):
    name, verb, gerund, after = "pause", "paused", "Pausing", Status.PAUSED


@dataclass(frozen=True, slots=True, kw_only=True)
class Resume(Change):
    name, verb, gerund, after = "resume", "resumed", "Resuming", Status.ACTIVE


@dataclass(frozen=True, slots=True, kw_only=True)
class End(Change):
    name, verb, gerund, after = "end", "ended", "Ending", Status.ENDED


CHANGES: dict[str, type[Change]] = {kind.name: kind for kind in (Pause, Resume, End)}
"""Each change of status by its name: pause, resume and end."""

type RoomAction = Create | Rename | Change
