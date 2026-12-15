"""FileService and start_files: a record written and read back, a retry after a restart, the
listeners, the sweep at start, a missing file, an impossible history, no name in any log, and
the room lock under racing uploads."""

import threading
from pathlib import Path

import pytest

from horkos.config import FilesSection
from horkos.files import FileChange, FileRefused, FileService, FileStore, Stored
from horkos.files import start_files as start
from horkos.ledger import LedgerStore, NewEvent
from horkos.rooms import Create, End, load_book
from horkos.server import ServeError
from horkos.server.context import open_context
from tests.files.records_kit import WHO, Books, books_in, record, stored
from tests.log_kit import Logs
from tests.server.kit import loaded_config
from tests.threads.kit import every_event

NAME = "secret plan.md"
"""A name no log may hold."""


def put(store: FileStore, data: bytes, name: str = NAME) -> Stored:
    with store.upload(name) as upload:
        upload.write(data)
        return upload.finish()


def restart(books: Books) -> FileService:
    return start(books.ledger, books.rooms, FilesSection(), books.folder)


def test_an_upload_is_recorded_and_read_back_by_its_id(tmp_path: Path) -> None:
    """The danger: a record that isn't what was kept, or an id that names something else."""
    with books_in(tmp_path) as books:
        books.rooms.handle(Create(**WHO))
        file = put(books.files.store, b"# Plan\n")
        done = books.files.handle(record("R-1", file))
        assert done.event is not None
        assert (done.changed, done.message) == (True, f"Recorded F-{done.event.seq} in R-1.")
        again = restart(books).book.record(done.event.seq)
        assert again is not None
        assert again == done.record
        assert (again.id, again.room, again.sha256, again.size, again.name, again.by) == (
            f"F-{done.event.seq}", "R-1", file.sha256, 7, NAME, "dana")  # fmt: skip


def test_a_retry_by_key_after_a_restart_gives_the_record_back(tmp_path: Path) -> None:
    """The keys come back from the ledger, so a retry after a restart never records twice."""
    with books_in(tmp_path) as books:
        books.rooms.handle(Create(**WHO))
        first = books.files.handle(record("R-1", stored("a"), "k1"))
        last = books.ledger.reader.last_seq()
        again = restart(books).handle(record("R-1", stored("a"), "k1"))
        assert (again.changed, again.record, again.event) == (False, first.record, None)
        assert books.ledger.reader.last_seq() == last


def test_a_listener_is_told_once_and_one_that_raises_is_logged(tmp_path: Path, logs: Logs) -> None:
    """A listener's bug never undoes a record that stands, nor stops the next listener."""
    told: list[FileChange] = []

    def broken(change: FileChange) -> None:
        raise RuntimeError("the live view fell over")

    with books_in(tmp_path) as books:
        books.rooms.handle(Create(**WHO))
        books.files.subscribe(broken)
        books.files.subscribe(told.append)
        done = books.files.handle(record("R-1", stored("a")))
        books.files.handle(record("R-1", stored("a")))  # Unchanged: no one is told.
        assert books.files.book.record(done.record.seq) == done.record
    assert told == [FileChange(done.event, done.record)]  # type: ignore[arg-type]
    assert logs.one("files.listener_failed")["fields"] == {"room": "R-1", "file": done.record.id}


def test_the_sweep_removes_only_what_no_record_names(tmp_path: Path, logs: Logs) -> None:
    """Bytes kept for an upload that was then refused go at the next start; recorded ones stay."""
    with books_in(tmp_path) as books:
        books.rooms.handle(Create(**WHO))
        kept = put(books.files.store, b"kept\n")
        books.files.handle(record("R-1", kept))
        stray = put(books.files.store, b"refused after it was kept\n")
        restarted = restart(books)
        assert restarted.store.hashes() == [kept.sha256]
        assert not restarted.store.path_of(stray.sha256).exists()
        assert restarted.store.path_of(stray.sha256).parent.is_dir()
        assert restarted.store.remove(stray.sha256) == 0
    assert logs.one("files.swept")["fields"] == {"count": 1, "bytes": 26}
    assert logs.events("files.loaded")[-1]["message"] == "Read 1 file in 1 room, 0.0 MiB."


def test_a_missing_file_is_logged_and_the_server_starts(tmp_path: Path, logs: Logs) -> None:
    """Refusing to start over one lost file would take the whole room down."""
    with books_in(tmp_path) as books:
        books.rooms.handle(Create(**WHO))
        file = put(books.files.store, b"lost\n")
        books.files.handle(record("R-1", file))
        books.files.store.path_of(file.sha256).unlink()
        assert restart(books).book.named(file.sha256)
    missing = logs.one("files.missing")
    assert (missing["fields"], missing["level"]) == ({"count": 1}, "warning")


def test_an_impossible_history_stops_the_start_with_its_seq(tmp_path: Path) -> None:
    """Horkos never guesses which files a room holds, and the ledger is closed."""
    ledger = tmp_path / "ledger.db"
    payload = {"room": "R-9", "sha256": "0" * 64, "size": 1, "kind": "text",
               "media_type": "text/plain", "name": "x", "via": "token"}  # fmt: skip
    with LedgerStore.create(ledger) as store:
        store.append(NewEvent("files:R-9", "file.uploaded", "dana", payload))
    with pytest.raises(ServeError) as caught:
        open_context(loaded_config(tmp_path), ledger, tmp_path)
    assert caught.value.code == "files.bad-history"
    assert "at event 1: it's for R-9, a room that doesn't exist." in caught.value.what
    LedgerStore.open(ledger).close()  # Closed: a new writer opens it.


def test_no_log_holds_a_file_name(tmp_path: Path, logs: Logs) -> None:
    """A file's name is what a person typed: never in a log, at start or at any record."""
    with books_in(tmp_path) as books:
        books.rooms.handle(Create(**WHO))
        books.files.subscribe(lambda change: 1 / 0)  # type: ignore[func-returns-value]
        books.files.handle(record("R-1", put(books.files.store, b"plan\n"), "k"))
        put(books.files.store, b"stray\n")
        books.files.store.path_of(put(books.files.store, b"x\n").sha256).unlink()
        restart(books)
    logs.one("files.recorded")
    assert NAME not in logs.text
    assert not any(NAME in str(line) for line in logs.files())


def race(books: Books, uploads: list[list[Stored]], end_after: int = 0) -> list[object]:
    """Each list of uploads into R-1 in a thread of its own, all at once; with `end_after`, one
    more thread ends R-1 once that many have an answer, so the rest race the end."""
    results: list[object] = []
    keep, underway = threading.Lock(), threading.Event()
    start_line = threading.Barrier(len(uploads) + bool(end_after))

    def upload(files: list[Stored]) -> None:
        start_line.wait()
        for file in files:
            try:
                found: object = books.files.handle(record("R-1", file))
            except FileRefused as error:
                found = error
            with keep:
                results.append(found)
                if len(results) >= end_after:
                    underway.set()

    def ender() -> None:
        start_line.wait()
        underway.wait(60)
        books.rooms.handle(End(**WHO, room="R-1", reason="Done"))

    workers = [threading.Thread(target=upload, args=(each,)) for each in uploads]
    workers += [threading.Thread(target=ender)] if end_after else []
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(60)
    assert not any(worker.is_alive() for worker in workers)
    assert load_book(books.ledger.reader) == books.rooms.book
    assert restart(books).book == books.files.book
    return results


def test_two_uploads_that_fit_alone_but_not_together_record_one(tmp_path: Path) -> None:
    """The danger: both pass the quota check, then both are written, past the quota."""
    with books_in(tmp_path) as books:
        books.rooms.handle(Create(**WHO))
        results = race(books, [[stored(letter * 600)] for letter in "abcdefgh"])
        assert books.files.book.usage("R-1") == 600
    refused = [each.code for each in results if isinstance(each, FileRefused)]
    assert (len(results), refused) == (8, ["files.room-full"] * 7)
    print(f"concurrency: 1 of 8 racing uploads recorded, 7 refused with {refused[0]}")


def test_no_upload_lands_after_its_room_ended(tmp_path: Path) -> None:
    """The danger: an upload decided while the room was active, committed after room.ended."""
    with books_in(tmp_path, quota=100_000) as books:
        books.rooms.handle(Create(**WHO))
        uploads = [[stored(f"{n}.{r}" * 10) for r in range(10)] for n in range(20)]
        results = race(books, uploads, end_after=50)
        events = every_event(books.ledger)
    ended = next(each.seq for each in events if each.type == "room.ended")
    recorded = [each.seq for each in events if each.type == "file.uploaded"]
    refused = [each.code for each in results if isinstance(each, FileRefused)]
    assert all(seq < ended for seq in recorded)
    assert (len(recorded) + len(refused), set(refused)) == (200, {"files.room-ended"})
    assert len(recorded) >= 50
    print(f"concurrency: {len(recorded)} of 200 uploads recorded before room.ended at seq "
          f"{ended}, {len(refused)} refused with files.room-ended")  # fmt: skip
