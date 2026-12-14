"""horkos.rooms: rooms, and the one writer of their events.

A room is one stretch of work between you and your agents, from the moment you open it to the
moment you end it: you can name it, pause it so nothing runs in it, resume it, and end it for
good, and Horkos records who did each and why, so a room's state is always rebuilt from its
history and never guessed.

The package, in the order a change flows through it:

    text.py      the title and reason rules, and the default title
    model.py     Status, Stamp, Room and RoomBook, with lookup by reference
    actions.py   Create, Rename, Pause, Resume and End
    events.py    the room.* event types, their streams and payloads, and ReplayError
    errors.py    RoomError and each kind of refusal
    decide.py    decide(book, action, settings, now): pure, by the fixed order of checks
    evolve.py    evolve(book, event): pure, the only code that turns events into rooms
    service.py   RoomService: the one writer, its lock, and its listeners
    replay.py    load_book(reader): room events only, upcast, evolved
    start.py     start_rooms: the service as the server starts it, the first room included
    history.py   a room's history, a page at a time
    describe.py  a room as JSON, the list's order, and STATUS_TONES
    commands.py  horkos rooms and horkos rooms show, which read the ledger
    changes.py   horkos rooms new, rename, pause, resume and end, through the server
    cli.py       register(), which adds them to the root app

Docs: docs/reference/rooms.md, and ADR-0010 for the pattern every book on the ledger follows.
"""

from horkos.rooms.actions import Create, End, Pause, Rename, Resume, RoomAction
from horkos.rooms.decide import Decision, Refused, Unchanged, Write, decide
from horkos.rooms.errors import RoomError
from horkos.rooms.events import ReplayError, stream_for
from horkos.rooms.evolve import evolve
from horkos.rooms.model import EMPTY, Room, RoomBook, Stamp, Status
from horkos.rooms.replay import load_book
from horkos.rooms.service import Outcome, RoomChange, RoomService
from horkos.rooms.start import start_rooms

__all__ = [
    "EMPTY",
    "Create",
    "Decision",
    "End",
    "Outcome",
    "Pause",
    "Refused",
    "Rename",
    "ReplayError",
    "Resume",
    "Room",
    "RoomAction",
    "RoomBook",
    "RoomChange",
    "RoomError",
    "RoomService",
    "Stamp",
    "Status",
    "Unchanged",
    "Write",
    "decide",
    "evolve",
    "load_book",
    "start_rooms",
    "stream_for",
]
