"""A stateful test of rooms, threads and posts together: Hypothesis opens, pauses, resumes and
ends rooms; opens, renames, tags, completes and reopens threads; posts with random texts and keys;
changes limits; and restarts, in any order, through the real services on a real ledger. After
every step it checks that rebuilding both books from the ledger gives exactly both services'
books, and the rules that must always hold.

Opened threads go into a Bundle for later rules to act on; a refused opening returns multiple()
with nothing in it. Run with the ci profile by default, and the local one, ten times as many, with
`--hypothesis-profile local`. Source, checked 14 Dec 2026:
https://hypothesis.readthedocs.io/en/latest/stateful.html (Bundle, multiple, consumes, invariant)
"""

import shutil
import tempfile
from pathlib import Path

from hypothesis import event
from hypothesis import strategies as st
from hypothesis.stateful import (
    Bundle,
    MultipleResults,
    RuleBasedStateMachine,
    initialize,
    invariant,
    multiple,
    precondition,
    rule,
)

from horkos.ledger import LedgerStore
from horkos.rooms import Create, End, Pause, Resume, RoomError, RoomService, load_book
from horkos.threads import Outcome, Settings, ThreadService, load_threads
from horkos.threads.actions import ThreadAction
from horkos.threads.decision import main_title
from horkos.threads.messages import newest_message, one_message
from tests.rooms import kit as rooms_kit
from tests.threads import kit

ROOMS = st.sampled_from(["R-1", "R-1", "r-1", "2", "R-2", "R-3", "R-9"])
VALID_TITLES = st.sampled_from(["Checkout API", " Checkout  api ", "Main", "🚀", "Docs", "Docs"])
BAD_TITLES = st.one_of(st.sampled_from(["", "a\u202eb"]), st.text(max_size=6))
TITLES = st.one_of(VALID_TITLES, VALID_TITLES, BAD_TITLES)
IDS = st.one_of(st.none(), st.none(), st.sampled_from(["checkout-api", "docs", "main", "Bad"]))
TAGS = st.lists(st.sampled_from(["a", "b", "c", "a", "b", "d", "Bad"]), max_size=3).map(tuple)
VALID_TEXTS = st.sampled_from(["Hi", " Hi \n", "one\r\ntwo", "\tcode"])
TEXTS = st.one_of(VALID_TEXTS, VALID_TEXTS, st.sampled_from(["", "\x1b[2J", "a\u202eb"]),
                  st.text(max_size=8))  # fmt: skip
KEYS = st.one_of(st.none(), st.none(), st.sampled_from(["k1", "k2"]))
REASONS = st.sampled_from([None, "Done", "Done", "Done", "", "\x07"])
MATCHES = st.sampled_from(["none", "none", "current", "stale"])
OTHER_THREADS = st.tuples(ROOMS, st.sampled_from(["main", "MAIN", "nope"]))


class BooksMachine(RuleBasedStateMachine):
    threads = Bundle("threads")
    some_thread = st.one_of(threads, threads, threads, OTHER_THREADS)
    """Mostly a thread opened before, sometimes main or one that isn't there."""

    def __init__(self) -> None:
        super().__init__()
        self.folder = Path(tempfile.mkdtemp())
        self.path = self.folder / "ledger.db"
        self.clock = kit.FakeClock()
        self.settings = kit.settings(tags=["a", "b", "c"], max_tags=2, max_open=3,
                                     reason_required=["reopen"])  # fmt: skip
        self.store = LedgerStore.create(self.path, clock=self.clock)
        self.rooms, self.service = self._services()
        self.posts: dict[str, list[int]] = {}
        """Each messages stream's posts, as the results said, oldest first."""

    def _services(self) -> tuple[RoomService, ThreadService]:
        book = load_book(self.store.reader)
        rooms = RoomService(self.store, rooms_kit.settings(max_active=2), self.clock,
                            rooms_kit.ZONE, book)  # fmt: skip
        found = load_threads(self.store.reader, rooms.book)
        return rooms, ThreadService(self.store, rooms, self.settings, self.clock, found,
                                    file_book=kit.no_files)  # fmt: skip

    def _do(self, action: ThreadAction | Create | Pause | Resume | End) -> Outcome | None:
        """Run `action`, and check it wrote one event if it changed something and none if not."""
        before = self.store.reader.last_seq()
        handle = self.service.handle if not isinstance(action, Create | Pause | Resume | End) \
            else self.rooms.handle  # fmt: skip
        try:
            done = handle(action)  # type: ignore[arg-type]
        except RoomError as error:
            event(f"{type(action).__name__}: {error.code}")
            assert self.store.reader.last_seq() == before
            return None
        event(f"{type(action).__name__}: {'changed' if done.changed else 'unchanged'}")
        assert self.store.reader.last_seq() - before == (1 if done.changed else 0)
        if isinstance(done, Outcome) and done.changed and done.posted is not None:
            self.posts.setdefault(done.posted.stream, []).append(done.posted.seq)
        return done if isinstance(done, Outcome) else None

    @initialize()
    def two_rooms(self) -> None:
        """R-1 active and R-2 paused, so most steps act on rooms that exist."""
        self._do(Create(**kit.WHO))
        self._do(Create(**kit.WHO, paused=True))

    @rule(paused=st.booleans())
    def open_room(self, paused: bool) -> None:
        self._do(Create(**kit.WHO, paused=paused))

    @rule(kind=st.sampled_from([Pause, Resume, End]), room=ROOMS)
    def change_room(self, kind: type[Pause | Resume | End], room: str) -> None:
        self._do(kind(**kit.WHO, room=room, reason="Done"))

    @rule(target=threads, room=ROOMS, title=TITLES, given=IDS, tags=TAGS, key=KEYS)
    def open_thread(self, room: str, title: str, given: str | None, tags: tuple[str, ...],
                    key: str | None) -> MultipleResults[tuple[str, str]]:  # fmt: skip
        action = kit.open_thread(room, title, id=given, tags=tags,
                                 key=f"threads.open:{key}" if key else None)  # fmt: skip
        done = self._do(action)
        return multiple((done.thread.room, done.thread.id)) if done else multiple()

    def _match(self, room: str, thread: str, match: str) -> tuple[int, ...] | None:
        found = self.rooms.book.find(room)
        current = found and self.service.book.thread(self.rooms.book, found.id, thread,
                                                     main_title(self.settings))  # fmt: skip
        if match == "none" or not current:
            return None
        return (current.revision,) if match == "current" else (current.revision + 1,)

    @rule(where=some_thread, title=TITLES, match=MATCHES)
    def rename(self, where: tuple[str, str], title: str, match: str) -> None:
        self._do(kit.rename(*where, title, if_match=self._match(*where, match)))

    @rule(where=some_thread, add=TAGS, remove=TAGS, match=MATCHES)
    def tag(self, where: tuple[str, str], add: tuple[str, ...], remove: tuple[str, ...],
            match: str) -> None:  # fmt: skip
        remove = tuple(each for each in remove if each not in add)  # The API refuses both.
        self._do(kit.tag(*where, add=add, remove=remove, if_match=self._match(*where, match)))

    @rule(where=some_thread, reopen=st.booleans(), reason=REASONS)
    def change_thread(self, where: tuple[str, str], reopen: bool, reason: str | None) -> None:
        self._do((kit.reopen if reopen else kit.complete)(*where, reason=reason))

    def _completed(self) -> list[tuple[str, str]]:
        return sorted((t.room, t.id) for t in self.service.book.threads.values()
                      if t.status == "completed")  # fmt: skip

    @precondition(lambda self: bool(self._completed()))
    @rule(index=st.integers(0, 9), reason=REASONS)
    def reopen_a_completed_thread(self, index: int, reason: str | None) -> None:
        """Reopening needs a thread completed before: this picks one, so reopens happen."""
        completed = self._completed()
        self._do(kit.reopen(*completed[index % len(completed)], reason=reason))

    @rule(where=some_thread, text=TEXTS, key=KEYS)
    def post(self, where: tuple[str, str], text: str, key: str | None) -> None:
        self._do(kit.post(*where, text, key=f"messages.post:{key}" if key else None))

    @rule(max_open=st.integers(1, 4), max_tags=st.integers(0, 3))
    def set_limits(self, max_open: int, max_tags: int) -> None:
        """Lowering a limit never completes a thread or untags one."""
        self.settings = Settings(
            self.settings.threads.model_copy(update={"max_open": max_open, "max_tags": max_tags}),
            self.settings.messages,
        )
        self.service.settings = self.settings

    @rule()
    def restart(self) -> None:
        self.store.close()
        self.store = LedgerStore.open(self.path, clock=self.clock)
        self.rooms, self.service = self._services()

    @invariant()
    def the_ledger_rebuilds_both_books(self) -> None:
        rooms = load_book(self.store.reader)
        assert rooms == self.rooms.book
        assert load_threads(self.store.reader, rooms) == self.service.book

    @invariant()
    def no_post_in_a_completed_thread_or_an_ended_room(self) -> None:
        completed: set[str] = set()
        ended: set[str] = set()
        for each in kit.every_event(self.store):
            name = each.stream.split(":", 1)[1]
            if each.type == "room.ended":
                ended.add(name)
            elif each.type == "thread.completed":
                completed.add(name)
            elif each.type == "thread.reopened":
                completed.discard(name)
            elif each.type == "message.posted":
                assert name not in completed, each
                assert str(each.payload["room"]) not in ended, each

    @invariant()
    def ids_are_unique_and_main_has_no_lifecycle(self) -> None:
        opened = [e.stream for e in kit.every_event(self.store) if e.type == "thread.opened"]
        assert len(opened) == len(set(opened))
        assert not any(e.stream.endswith("/main") for e in kit.every_event(self.store)
                       if e.stream.startswith("thread:"))  # fmt: skip

    @invariant()
    def every_message_resolves_and_last_message_is_the_newest(self) -> None:
        reader = self.store.reader
        for stream, seqs in self.posts.items():
            for seq in seqs:
                found = one_message(reader, seq)
                assert found is not None
                assert found.stream == stream
        title = main_title(self.settings)
        for room in self.rooms.book.rooms.values():
            every = [self.service.book.thread(self.rooms.book, room.id, "main", title),
                     *self.service.book.in_room(room.id)]  # fmt: skip
            for thread in every:
                assert thread is not None
                newest = newest_message(reader, thread)
                posted = self.posts.get(f"messages:{thread.ref}")
                assert (newest.seq if newest else None) == (posted[-1] if posted else None)

    def teardown(self) -> None:
        self.store.close()
        shutil.rmtree(self.folder, ignore_errors=True)


TestBooksMachine = BooksMachine.TestCase
