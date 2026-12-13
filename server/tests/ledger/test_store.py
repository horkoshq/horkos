"""store.py and transaction.py: create and open, appends that are all or nothing, idempotent
retries, and numbers a retry never uses up."""

import sqlite3
import threading
from pathlib import Path

import pytest

from horkos.ledger import LedgerError, LedgerReader, LedgerStore, NewEvent, Transaction
from tests.ledger.helpers import START, FakeClock, event, fill


def test_create_twice_and_open(ledger_file: Path, clock: FakeClock) -> None:
    with LedgerStore.create(ledger_file, clock=clock) as store:
        first = store.append(event(1))
    with LedgerStore.create(ledger_file, clock=clock) as store:
        assert store.get(1) == first
    with LedgerStore.open(ledger_file, clock=clock) as store:
        assert store.append(event(2)).seq == 2


def test_closed_says_whether_close_has_run(ledger_file: Path, clock: FakeClock) -> None:
    store = LedgerStore.create(ledger_file, clock=clock)
    assert store.closed is False
    store.close()
    assert store.closed is True


def test_open_needs_a_ledger(tmp_path: Path) -> None:
    with pytest.raises(LedgerError, match="There's no ledger at"):
        LedgerStore.open(tmp_path / "ledger.db")
    other = tmp_path / "other.db"
    with sqlite3.connect(other) as connection:
        connection.execute("CREATE TABLE notes (text TEXT)")
    connection.close()
    for opener in (LedgerStore.open, LedgerStore.create, LedgerReader.open):
        with pytest.raises(LedgerError, match="without the ledger's tables") as caught:
            opener(other)
        assert caught.value.fix == "check the path."


def test_a_newer_schema_is_refused(store: LedgerStore, ledger_file: Path) -> None:
    connection = sqlite3.connect(ledger_file, autocommit=True)
    connection.execute("PRAGMA user_version = 2")
    connection.close()
    with pytest.raises(LedgerError, match="version 2, from a newer Horkos") as caught:
        LedgerStore.open(ledger_file)
    assert caught.value.fix == "update Horkos to a version that reads ledger version 2."
    backup = ledger_file.with_name("ledger.db.v1.bak")
    backup.write_bytes(b"")
    with pytest.raises(LedgerError) as caught:
        LedgerStore.open(ledger_file, migrate="auto")
    assert caught.value.fix == f"update Horkos, or restore the backup it made: {backup}."


def test_append_numbers_and_times_events(store: LedgerStore, clock: FakeClock) -> None:
    first = store.append(event(1, key="ask-1"))
    assert (first.seq, first.time, first.payload, first.key) == (1, START + 1000, {"n": 1}, "ask-1")
    assert [stored.seq for stored in fill(store, 3)] == [2, 3, 4]
    assert {stored.time for stored in store.page().events[:3]} == {START + 2000}


def test_times_never_go_back(store: LedgerStore, clock: FakeClock) -> None:
    store.append(event(1))
    clock.now -= 60_000_000  # The system clock steps back a minute.
    assert store.append(event(2)).time == START + 1000
    clock.now += 120_000_000
    assert store.append(event(3)).time > START + 1000


def test_the_same_key_twice_writes_once(store: LedgerStore) -> None:
    first = store.append(event(1, key="ask-1"))
    again = store.append(event(1, key="ask-1"))
    assert again == first
    assert store.stats().count == 1


def test_the_same_key_in_one_batch(store: LedgerStore) -> None:
    stored = store.append_many([event(1, key="ask-1"), event(2), event(1, key="ask-1")])
    assert [each.seq for each in stored] == [1, 2, 1]
    assert store.stats().count == 2


def test_a_key_used_for_another_event(store: LedgerStore) -> None:
    store.append(event(1, key="ask-1"))
    for changed in (event(2, key="ask-1"), event(1, key="ask-1", actor="planner")):
        with pytest.raises(LedgerError, match="key ask-1 was used for a different event, seq 1"):
            store.append(changed)
    assert store.stats().count == 1


def test_a_failure_mid_batch_keeps_nothing(store: LedgerStore) -> None:
    store.append(event(1, key="ask-1"))
    with pytest.raises(LedgerError, match="different event"):
        store.append_many([event(2), event(3), event(9, key="ask-1"), event(4)])
    assert store.stats().count == 1
    assert store.append(event(2)).seq == 2  # The rolled-back seqs were never used.


def test_an_exception_rolls_the_transaction_back(store: LedgerStore) -> None:
    def fail_midway() -> None:
        with store.transaction() as work:
            work.append(event(1))
            work.next_number("ask")
            raise RuntimeError("the caller failed")

    with pytest.raises(RuntimeError):
        fail_midway()
    assert store.stats().count == 0
    assert store.next_number("ask") == 1


def test_one_transaction_at_a_time(store: LedgerStore) -> None:
    with store.transaction() as work:
        with pytest.raises(LedgerError, match="open on this store already"):
            store.append(event(1))
        work.append(event(1))
    with pytest.raises(LedgerError, match="transaction has ended"):
        work.append(event(2))
    assert store.stats().count == 1


def test_next_number_per_name(store: LedgerStore) -> None:
    assert [store.next_number("ask") for _ in range(3)] == [1, 2, 3]
    assert store.next_number("unit") == 1
    with pytest.raises(LedgerError, match="sequence name"):
        store.next_number("an ask")


def test_a_retry_returns_the_recorded_number(store: LedgerStore) -> None:
    ask = NewEvent("room:R-1", "ask.created", "dana", {"title": "Acme"}, key="ask-1")
    with store.transaction() as work:
        first, number = work.append_numbered("ask", ask)
    with store.transaction() as work:  # The caller timed out and tries again.
        again, again_number = work.append_numbered("ask", ask)
    assert (again, again_number) == (first, number) == (first, 1)
    assert first.payload == {"number": 1, "title": "Acme"}
    assert store.next_number("ask") == 2  # The retry used no number.


def numbered(store: LedgerStore, new: NewEvent) -> None:
    with store.transaction() as work:
        work.append_numbered("ask", new)


def test_a_numbered_key_used_for_another_event(store: LedgerStore) -> None:
    store.append(event(1, key="ask-1"))
    with pytest.raises(LedgerError, match="different event"), store.transaction() as work:
        work.append_numbered("ask", event(2, key="ask-1"))
    with store.transaction() as work:
        stored, number = work.append_numbered("ask", event(2, key="ask-2"), field="id")
    assert (stored.payload, number) == ({"n": 2, "id": 1}, 1)
    store.append(NewEvent("room:R-1", "ask.created", "dana", {"number": "A-1"}, key="ask-3"))
    retry = NewEvent("room:R-1", "ask.created", "dana", {}, key="ask-3")
    with pytest.raises(LedgerError, match="key ask-3 has no whole number"):
        numbered(store, retry)
    with pytest.raises(LedgerError, match="has a n already"), store.transaction() as work:
        work.append_numbered("ask", event(3), field="n")


def test_a_refused_write_is_a_ledger_error() -> None:
    class Refusing:
        def execute(self, sql: str, parameters: tuple[object, ...]) -> sqlite3.Cursor:
            raise sqlite3.IntegrityError("CHECK constraint failed: time >= 0")

    work = Transaction(Refusing(), 0)  # type: ignore[arg-type]
    with pytest.raises(LedgerError, match="refused the write: CHECK constraint failed"):
        work.append(event(1))


def test_threads_share_one_store(store: LedgerStore) -> None:
    def write(thread: int) -> None:
        for n in range(20):
            store.append(event(n % 10, key=f"t{thread}-{n % 10}"))  # Half are retries.

    threads = [threading.Thread(target=write, args=(each,)) for each in range(4)]
    for each in threads:
        each.start()
    for each in threads:
        each.join()
    assert store.stats().count == 40


def test_a_reader_reads_while_the_writer_holds_a_transaction(
    store: LedgerStore, ledger_file: Path
) -> None:
    fill(store, 2)
    with LedgerReader.open(ledger_file) as reader, store.transaction() as work:
        work.append(event(3))
        assert reader.stats().count == 2  # Not blocked, and sees the last commit.
        assert [each.seq for each in reader.page().events] == [2, 1]
    with LedgerReader.open(ledger_file) as reader:
        assert reader.stats().count == 3


def test_a_transaction_sqlite_already_rolled_back(store: LedgerStore) -> None:
    """SQLite rolls a transaction back itself after some errors, such as a full disk."""

    def full_disk() -> None:
        with store.transaction() as work:
            work.append(event(1))
            work._connection.execute("ROLLBACK")  # pyright: ignore[reportPrivateUsage]
            raise sqlite3.OperationalError("database or disk is full")

    with pytest.raises(sqlite3.OperationalError, match="disk is full"):
        full_disk()
    assert store.append(event(1)).seq == 1


def test_a_clock_that_fails_leaves_no_transaction_open(ledger_file: Path) -> None:
    def broken() -> int:
        raise OSError("no clock")

    with LedgerStore.create(ledger_file, clock=broken) as store:
        with pytest.raises(OSError, match="no clock"):
            store.append(event(1))
        with pytest.raises(OSError, match="no clock"):
            store.append(event(1))  # Not "a transaction is open already".


def test_a_reader_refuses_a_newer_schema(store: LedgerStore, ledger_file: Path) -> None:
    connection = sqlite3.connect(ledger_file, autocommit=True)
    connection.execute("PRAGMA user_version = 2")
    connection.close()
    with pytest.raises(LedgerError, match="version 2, from a newer Horkos"):
        LedgerReader.open(ledger_file)
