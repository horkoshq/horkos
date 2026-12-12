"""schema.sql: the triggers refuse every change to an event, even through raw SQL from another
connection, and the views read the way people expect."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from horkos.ledger import LedgerStore
from tests.ledger.helpers import event, fill

APPEND_ONLY = "the ledger is append-only"
NEVER_BACK = "a sequence never goes back"
INSERT = (
    "INSERT INTO events (seq, time, stream, type, version, actor, payload, key) "
    "VALUES (?, ?, 'room:R-1', 'ask.created', 1, 'dana', ?, ?)"
)
"""seq, time, payload and key. A seq of None lets SQLite pick it."""
REPLACE = INSERT.replace("INSERT", "INSERT OR REPLACE", 1)


@pytest.fixture
def raw(store: LedgerStore, ledger_file: Path) -> Iterator[sqlite3.Connection]:
    """A plain sqlite3 connection, as another tool would open the file, with two events in."""
    fill(store, 2)
    store.next_number("ask")
    connection = sqlite3.connect(ledger_file, autocommit=True)
    yield connection
    connection.close()


def refused(connection: sqlite3.Connection, sql: str, message: str = APPEND_ONLY) -> None:
    with pytest.raises(sqlite3.IntegrityError, match=message):
        connection.execute(sql)


def test_update_and_delete_are_refused(raw: sqlite3.Connection) -> None:
    refused(raw, "UPDATE events SET actor = 'mallory' WHERE seq = 1")
    refused(raw, "UPDATE events SET payload = '{}'")
    refused(raw, "DELETE FROM events WHERE seq = 2")
    refused(raw, "DELETE FROM events")  # No truncate shortcut: the trigger turns it off.
    assert raw.execute("SELECT count(*) FROM events").fetchone() == (2,)


def test_replace_and_inserts_out_of_order_are_refused(raw: sqlite3.Connection) -> None:
    now: int = raw.execute("SELECT max(time) FROM events").fetchone()[0]
    for sql, seq, time in [
        (REPLACE, 1, now),  # Would delete event 1 and fire no delete trigger.
        (INSERT, 1, now),
        (INSERT, 0, now),
        (INSERT, None, now - 1),  # Earlier than the last event.
    ]:
        with pytest.raises(sqlite3.IntegrityError, match=APPEND_ONLY):
            raw.execute(sql, (seq, time, "{}", None))
    raw.execute(INSERT, (None, now, "{}", None))  # The same time is fine.
    raw.execute(INSERT, (10, now, "{}", None))  # So is a seq after the last.
    assert raw.execute("SELECT seq FROM events").fetchall() == [(1,), (2,), (3,), (10,)]


def test_a_stored_key_cant_be_replaced(store: LedgerStore, raw: sqlite3.Connection) -> None:
    store.append(event(9, key="k-1"))
    with pytest.raises(sqlite3.IntegrityError, match=APPEND_ONLY):
        raw.execute(REPLACE, (None, 2**60, "{}", "k-1"))
    assert store.get(3) == store.append(event(9, key="k-1"))


def test_the_payload_must_be_json(raw: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError, match="json_valid"):
        raw.execute(INSERT, (None, 2**60, "not json", None))


def test_a_sequence_only_goes_up(raw: sqlite3.Connection) -> None:
    refused(raw, "UPDATE sequences SET last = 0 WHERE name = 'ask'", NEVER_BACK)
    refused(raw, "UPDATE sequences SET name = 'unit' WHERE name = 'ask'", NEVER_BACK)
    refused(raw, "DELETE FROM sequences", NEVER_BACK)
    refused(raw, "INSERT OR REPLACE INTO sequences VALUES ('ask', 1)", NEVER_BACK)
    raw.execute("UPDATE sequences SET last = 5 WHERE name = 'ask'")
    assert raw.execute("SELECT * FROM sequences").fetchall() == [("ask", 5)]


def test_the_readable_views(raw: sqlite3.Connection) -> None:
    rows = raw.execute("SELECT seq, time, type FROM events_readable").fetchall()
    assert rows == [
        (1, "2026-12-10T09:00:00.001000Z", "ask.created"),
        (2, "2026-12-10T09:00:00.001000Z", "ask.created"),
    ]
    assert raw.execute("SELECT * FROM event_types").fetchall() == [
        ("ask.created", 2, "2026-12-10T09:00:00Z", "2026-12-10T09:00:00Z")
    ]


def test_only_the_indexes_the_queries_use(raw: sqlite3.Connection) -> None:
    names = raw.execute(
        "SELECT name FROM sqlite_schema WHERE type = 'index' AND sql IS NOT NULL ORDER BY name"
    ).fetchall()
    assert [name for (name,) in names] == [
        "events_by_actor",
        "events_by_key",
        "events_by_stream",
        "events_by_time",
        "events_by_type",
    ]
    assert raw.execute("PRAGMA user_version").fetchone() == (1,)
