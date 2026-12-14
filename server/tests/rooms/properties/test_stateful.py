"""A stateful test of the rooms: Hypothesis runs creates, renames, pauses, resumes and ends, with
random titles, reasons, keys and If-Match values, changes of max_active and restarts, in any
order, through the real service on a real ledger, and after every step checks that the live book
is exactly what the ledger rebuilds, and the rules that must always hold.

Run with the ci profile by default, and the local one, ten times as many, with
`--hypothesis-profile local`. Source, checked 14 Dec 2026:
https://hypothesis.readthedocs.io/en/latest/stateful.html
"""

import shutil
import tempfile
from pathlib import Path

from hypothesis import event
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule

from horkos.ledger import LedgerStore
from horkos.rooms import Outcome, RoomError, RoomService, load_book
from horkos.rooms.actions import RoomAction
from horkos.rooms.events import create_key
from horkos.rooms.model import Status
from tests.rooms import kit
from tests.rooms.kit import room_events

TEXTS = st.one_of(st.sampled_from(["Search", " Search ", "Plan", "", "A\u202eB"]),
                  st.text(max_size=6))  # fmt: skip
TITLES = st.one_of(st.none(), TEXTS)
REASONS = st.sampled_from([None, None, "Keys", "Shipped", " Keys ", "", "\x07"])
KEYS = st.one_of(st.none(), st.sampled_from(["a", "b", "c"]).map(create_key))
REFERENCES = st.sampled_from(["R-1", "r-1", "1", "R-2", "2", "r-3", "R-3", "4", "R-99", "nope"])
MATCHES = st.sampled_from(["none", "current", "stale"])
CHANGES = {"pause": kit.pause, "resume": kit.resume, "end": kit.end}


class RoomMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.folder = Path(tempfile.mkdtemp())
        self.path = self.folder / "ledger.db"
        self.clock = kit.FakeClock()
        self.settings = kit.settings(max_active=2)
        self.store = LedgerStore.create(self.path, clock=self.clock)
        self.service = self._service()
        self.numbers: list[int] = []
        self.grandfathered: set[str] = set()
        """Rooms active when max_active was set below the active count: they may stay active."""

    def _service(self) -> RoomService:
        book = load_book(self.store.reader)
        return RoomService(self.store, self.settings, self.clock, kit.ZONE, book)

    def _do(self, action: RoomAction) -> None:
        """Run `action`, and check it wrote one event if it changed a room and none otherwise."""
        before = self.store.reader.last_seq()
        known = set(self.service.book.rooms)
        try:
            done: Outcome | RoomError = self.service.handle(action)
        except RoomError as error:
            done = error
        written = self.store.reader.last_seq() - before
        changed = isinstance(done, Outcome) and done.changed
        label = done.code if isinstance(done, RoomError) else "changed" if changed else "unchanged"
        event(f"{type(action).__name__}: {label}")
        assert written == (1 if isinstance(done, Outcome) and done.changed else 0)
        if isinstance(done, Outcome) and done.room.id not in known:
            self.numbers.append(done.room.number)

    @rule(title=TITLES, paused=st.booleans(), key=KEYS)
    def create(self, title: str | None, paused: bool, key: str | None) -> None:
        self._do(kit.create(title=title, paused=paused, key=key))

    @rule(reference=REFERENCES, title=TEXTS, match=MATCHES)
    def rename(self, reference: str, title: str, match: str) -> None:
        self._do(kit.rename(reference, title, if_match=self._match(reference, match)))

    @rule(kind=st.sampled_from(sorted(CHANGES)), reference=REFERENCES, reason=REASONS,
          match=MATCHES)  # fmt: skip
    def change(self, kind: str, reference: str, reason: str | None, match: str) -> None:
        self._do(CHANGES[kind](reference, reason=reason, if_match=self._match(reference, match)))

    def _match(self, reference: str, match: str) -> tuple[int, ...] | None:
        room = self.service.book.find(reference)
        if match == "none" or room is None:
            return None
        return (room.revision,) if match == "current" else (room.revision - 1,)

    @rule(limit=st.integers(1, 3))
    def set_limit(self, limit: int) -> None:
        self.settings = kit.settings(max_active=limit)
        self.service.settings = self.settings
        active = {room.id for room in self.service.book.with_status(Status.ACTIVE)}
        self.grandfathered = active if len(active) > limit else set()

    @rule()
    def restart(self) -> None:
        self.store.close()
        self.store = LedgerStore.open(self.path, clock=self.clock)
        self.service = self._service()

    @invariant()
    def the_ledger_rebuilds_the_live_book(self) -> None:
        assert load_book(self.store.reader) == self.service.book

    @invariant()
    def no_more_active_than_allowed(self) -> None:
        active = {room.id for room in self.service.book.with_status(Status.ACTIVE)}
        kept = len(active & self.grandfathered)
        assert len(active) <= max(self.settings.max_active, kept)

    @invariant()
    def numbers_only_go_up(self) -> None:
        assert self.numbers == sorted(set(self.numbers))
        assert sorted(self.service.book.numbers) == self.numbers

    @invariant()
    def each_revision_is_its_latest_event(self) -> None:
        latest = {each.stream: each.seq for each in room_events(self.store)}
        book = self.service.book
        assert {f"room:{room.id}": room.revision for room in book.rooms.values()} == latest

    def teardown(self) -> None:
        self.store.close()
        shutil.rmtree(self.folder, ignore_errors=True)


TestRoomMachine = RoomMachine.TestCase
