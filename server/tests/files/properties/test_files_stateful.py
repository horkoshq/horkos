"""A stateful test of file records: Hypothesis opens, pauses, resumes and ends rooms, uploads from a
small pool of contents and names, with and without keys, and restarts, in any order, through the
real services on a real ledger. After every step it checks that the book rebuilt from the ledger
equals the service's, that no room's usage passes its quota, that no record comes after its
room's room.ended, and that each room's usage is the sum of its distinct files' sizes.

Run with the ci profile by default, and the local one, ten times as many, with
`--hypothesis-profile local`. Its ledger doesn't sync to disk, as tests/threads/properties/ says
why. Source, checked 15 Dec 2026: https://hypothesis.readthedocs.io/en/latest/stateful.html
(RuleBasedStateMachine, rule, initialize, invariant)
"""

import shutil
import tempfile
from pathlib import Path

from hypothesis import event
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, rule

from horkos.files import FileRefused, load_files
from horkos.ledger import LedgerStore
from horkos.rooms import Create, End, Pause, Resume, RoomError, load_book
from tests.files.records_kit import WHO, record, services, stored
from tests.ledger.helpers import FakeClock
from tests.threads.kit import every_event
from tests.threads.properties.conftest import no_sync as no_sync

QUOTA = 1000
ROOMS = st.sampled_from(["R-1", "R-1", "r-2", "R-2", "3", "R-9"])
SIZES = st.sampled_from([("a", 100), ("b", 300), ("c", 500), ("d", 700), ("e", 1000), ("f", 1)])
"""Each content as a letter and how many bytes of it, so the same bytes come up again."""
NAMES = st.sampled_from(["bug.png", "bug.png", "other.png"])
KEYS = st.sampled_from([None, None, "k1", "k2"])


class FilesMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.folder = Path(tempfile.mkdtemp())
        self.clock = FakeClock()
        self.ledger = LedgerStore.create(self.folder / "ledger.db", clock=self.clock)
        self.books = services(self.ledger, self.folder, QUOTA, self.clock)

    @initialize()
    def two_rooms(self) -> None:
        self.books.rooms.handle(Create(**WHO))
        self.books.rooms.handle(Create(**WHO))

    def _room(self, action: Create | Pause | Resume | End) -> None:
        try:
            self.books.rooms.handle(action)
        except RoomError as error:
            event(f"{type(action).__name__}: {error.code}")

    @rule()
    def open_room(self) -> None:
        self._room(Create(**WHO))

    @rule(kind=st.sampled_from([Pause, Resume, End]), room=ROOMS)
    def change_room(self, kind: type[Pause | Resume | End], room: str) -> None:
        self._room(kind(**WHO, room=room, reason="Done"))

    @rule(room=ROOMS, content=SIZES, name=NAMES, key=KEYS)
    def upload(self, room: str, content: tuple[str, int], name: str, key: str | None) -> None:
        before = self.ledger.reader.last_seq()
        file = stored(content[0] * content[1], name)
        try:
            done = self.books.files.handle(record(room, file, key))
        except (RoomError, FileRefused) as error:
            event(f"upload: {error.code}")
            assert self.ledger.reader.last_seq() == before
            return
        event(f"upload: {'recorded' if done.changed else 'unchanged'}")
        assert self.ledger.reader.last_seq() - before == done.changed

    @rule()
    def restart(self) -> None:
        self.ledger.close()
        self.ledger = LedgerStore.open(self.folder / "ledger.db", clock=self.clock)
        self.books = services(self.ledger, self.folder, QUOTA, self.clock)

    @invariant()
    def the_ledger_rebuilds_the_book(self) -> None:
        """A few events a page, so a rebuild crosses pages as a large ledger's does."""
        rooms = load_book(self.ledger.reader)
        assert load_files(self.ledger.reader, rooms, "F", page=3) == self.books.files.book

    @invariant()
    def usage_is_the_distinct_sizes_and_never_past_the_quota(self) -> None:
        book = self.books.files.book
        for room in self.books.rooms.book.rooms:
            distinct = {each.sha256: each.size for each in book.in_room(room)}
            assert book.usage(room) == sum(distinct.values()) <= QUOTA

    @invariant()
    def no_record_comes_after_its_room_ended(self) -> None:
        ended: set[str] = set()
        for each in every_event(self.ledger):
            if each.type == "room.ended":
                ended.add(each.stream.removeprefix("room:"))
            elif each.type == "file.uploaded":
                assert each.payload["room"] not in ended, each

    def teardown(self) -> None:
        self.ledger.close()
        shutil.rmtree(self.folder, ignore_errors=True)


TestFilesMachine = FilesMachine.TestCase
