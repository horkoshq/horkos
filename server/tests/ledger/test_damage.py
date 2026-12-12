"""A damaged ledger: the store refuses it, readers and replay say it's damaged instead of
failing, the full check names the events lost, and export saves every other event."""

import io
import json
import sqlite3
from pathlib import Path

import pytest

from horkos.ledger import (
    EventFilter,
    Finding,
    LedgerError,
    LedgerReader,
    LedgerStore,
    export_jsonl,
    full_check,
    iter_events,
)
from horkos.ledger.errors import DamagedError
from horkos.ledger.integrity import read_error
from horkos.ledger.salvage import describe, seq_ranges
from tests.ledger.damage import zero_a_leaf
from tests.ledger.helpers import FakeClock, event
from tests.ledger.test_integrity import tamper

COUNT = 2000


@pytest.fixture
def lost(ledger_file: Path) -> tuple[int, int]:
    """A closed ledger of 2,000 events, one leaf of its events table zeroed: the seqs lost."""
    with LedgerStore.create(ledger_file, clock=FakeClock()) as store:
        store.append_many(
            [event(n, stream=f"unit:U-{n % 3}", title="Acme " * 5) for n in range(1, COUNT + 1)]
        )
    return zero_a_leaf(ledger_file)


def test_the_store_refuses_it(ledger_file: Path, lost: tuple[int, int]) -> None:
    with pytest.raises(DamagedError) as caught:
        LedgerStore.open(ledger_file)
    assert caught.value.what.startswith(f"The ledger at {ledger_file} is damaged: ")
    assert isinstance(caught.value, LedgerError)


def test_a_reader_and_replay_say_its_damaged(ledger_file: Path, lost: tuple[int, int]) -> None:
    with LedgerReader.open(ledger_file) as reader:
        assert reader.get(lost[0] - 1) is not None
        with pytest.raises(DamagedError, match="is damaged: SQLite can't read it"):
            reader.get(lost[0])
        with pytest.raises(DamagedError):
            list(iter_events(reader))


def test_the_full_check_names_the_events_lost(ledger_file: Path, lost: tuple[int, int]) -> None:
    findings = full_check(ledger_file)
    assert findings[0].where == "integrity_check"
    assert findings[1:] == [Finding("These events can't be read.", f"seq {lost[0]} to {lost[1]}")]


@pytest.mark.parametrize(
    "where", [EventFilter(), EventFilter(stream="unit:U-1"), EventFilter(after_seq=10, until=None)]
)
def test_export_saves_every_other_event(
    ledger_file: Path, lost: tuple[int, int], where: EventFilter
) -> None:
    out = io.BytesIO()
    with LedgerReader.open(ledger_file) as reader, pytest.raises(DamagedError) as caught:
        export_jsonl(reader, out, where)
    seqs = [json.loads(line)["seq"] for line in out.getvalue().splitlines()]
    expected = [
        n
        for n in range(1, COUNT + 1)
        if not lost[0] <= n <= lost[1]
        and (where.stream is None or f"unit:U-{n % 3}" == where.stream)
        and n > (where.after_seq or 0)
    ]
    assert seqs == expected
    missing = lost[1] - lost[0] + 1
    assert caught.value.what == (
        f"The ledger is damaged: {missing} events couldn't be read, seq {lost[0]} to {lost[1]}. "
        f"The {len(expected)} others were written."
    )


def test_matches_is_what_the_sql_asks(store: LedgerStore) -> None:
    store.append_many(
        [
            event(n, stream=f"unit:U-{n % 2}", type_=("ask.created", "review.verdict")[n % 2])
            for n in range(1, 13)
        ]
    )
    times = [each.time for each in store.page(EventFilter(), 20, newest_first=False).events]
    filters = [
        EventFilter(),
        EventFilter(stream="unit:U-1"),
        EventFilter(type="review."),
        EventFilter(type="ask.created", actor="dana"),
        EventFilter(actor="reviewer"),
        EventFilter(since=times[3], until=times[3] + 1),
        EventFilter(after_seq=2, before_seq=9),
    ]
    every = store.page(EventFilter(), 20, newest_first=False).events
    for where in filters:
        expected = [each.seq for each in store.page(where, 20, newest_first=False).events]
        assert [each.seq for each in every if where.matches(each)] == expected, where


def test_seq_ranges_in_words() -> None:
    assert seq_ranges([3, 4, 5, 9, 11, 12]) == [(3, 5), (9, 9), (11, 12)]
    assert describe([(3, 5)]) == "seq 3 to 5"
    assert describe([(3, 5), (9, 9), (11, 12)]) == "seq 3 to 5, seq 9 and seq 11 to 12"


def test_export_goes_on_when_every_event_can_still_be_read(
    store: LedgerStore, ledger_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A damaged index, say: no page can be read, but each event still can, apart from one
    deleted by another tool."""
    store.append_many([event(n) for n in range(1, 6)])
    tamper(ledger_file, "DROP TRIGGER events_refuse_delete", "DELETE FROM events WHERE seq = 3")

    def damaged_page(*_: object, **__: object) -> None:
        raise DamagedError("The ledger is damaged.")

    monkeypatch.setattr(LedgerReader, "page", damaged_page)
    out = io.BytesIO()
    with LedgerReader.open(ledger_file) as reader:
        assert export_jsonl(reader, out) == 4
    assert [json.loads(line)["seq"] for line in out.getvalue().splitlines()] == [1, 2, 4, 5]


def sqlite_error(code: int | None, name: str | None) -> sqlite3.OperationalError:
    """An error as sqlite3 raises it: with SQLite's extended code and its name, or neither."""
    error = sqlite3.OperationalError("disk I/O error")
    if code is not None:
        error.sqlite_errorcode = code
    if name is not None:
        error.sqlite_errorname = name
    return error


@pytest.mark.parametrize(
    ("error", "kind", "what"),
    [
        (sqlite_error(11, "SQLITE_CORRUPT"), DamagedError, "The ledger at {} is damaged: "),
        (sqlite_error(267, "SQLITE_CORRUPT_VTAB"), DamagedError, "The ledger at {} is damaged: "),
        (sqlite_error(26, "SQLITE_NOTADB"), LedgerError, "{} isn't a ledger: disk I/O error."),
        (
            sqlite_error(4874, "SQLITE_IOERR_SHMSIZE"),
            LedgerError,
            "Can't read the ledger at {}: disk I/O error (SQLITE_IOERR_SHMSIZE).",
        ),
        (
            sqlite_error(None, None),
            LedgerError,
            "Can't read the ledger at {}: disk I/O error (no SQLite error code).",
        ),
    ],
)
def test_only_corruption_is_damage(
    ledger_file: Path, error: sqlite3.OperationalError, kind: type[LedgerError], what: str
) -> None:
    found = read_error(ledger_file, error)
    assert type(found) is kind
    assert found.what.startswith(what.format(ledger_file))
    if kind is LedgerError and "Can't read" in what:
        assert found.fix == (
            "check that no other program holds it open and that the disk is sound, then try again."
        )
