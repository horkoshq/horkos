"""Integrity: a quick check before anything writes, and a full check on demand.

quick_check runs when the store opens a ledger to write. It reads every page once, in O(N), and
checks each row's CHECK and NOT NULL constraints and the types of a STRICT table, but not that
the indexes match the tables or that UNIQUE holds. full_check is read-only and runs
integrity_check, which adds those two in O(N log N), then the ledger's own rules: the version,
every table, trigger, index and view as schema.sql defines it, and the invariants of the events.

Sources, checked 12 Dec 2026:
- https://www.sqlite.org/pragma.html#pragma_quick_check and #pragma_integrity_check: what each
  checks and costs, and the single row "ok" when nothing is wrong.
- https://www.sqlite.org/stricttables.html: both check the type of every column of a STRICT table.
- https://www.sqlite.org/rescode.html: SQLITE_CORRUPT and SQLITE_NOTADB.
"""

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from horkos.backup_names import newest_backup
from horkos.ledger import layout
from horkos.ledger.connect import open_reader
from horkos.ledger.errors import DamagedError, LedgerError
from horkos.ledger.salvage import describe, one_by_one, seq_ranges

BATCH = 1000
OK = [("ok",)]
# SQLite's own tables, such as sqlite_stat1 that PRAGMA optimize writes, aren't the ledger's.
DEFINITIONS = (
    "SELECT type, name, sql FROM sqlite_schema WHERE sql IS NOT NULL "
    "AND type IN ('table', 'index', 'trigger', 'view') AND name NOT LIKE 'sqlite~_%' ESCAPE '~' "
    "ORDER BY type, name"
)
# Each event's seq and time in seq order, and whether its payload is a JSON object.
EVENTS = (
    "SELECT seq, time, CASE WHEN json_valid(payload) THEN json_type(payload) END "
    "FROM events ORDER BY seq"
)
# Scanned without the unique index, which integrity_check checks on its own.
REPEATED_KEYS = (
    "SELECT key, count(*) FROM events NOT INDEXED WHERE key IS NOT NULL "
    "GROUP BY key HAVING count(*) > 1"
)
BAD_SEQUENCES = "SELECT name, last FROM sequences WHERE typeof(last) <> 'integer' OR last < 1"
COMMENT = re.compile(r"--[^\n]*|/\*.*?\*/", re.DOTALL)
SPACE = re.compile(r"\s+")
AROUND = re.compile(r"\s*([(),;])\s*")


@dataclass(frozen=True, slots=True)
class Finding:
    """One problem full_check found: what is wrong, and where."""

    what: str
    where: str


def damaged(path: Path, detail: str) -> DamagedError:
    """The error for a damaged ledger, its fix naming the newest backup, if there is one."""
    backup = newest_backup(path)
    restore = f"restore the newest backup, {backup}," if backup else "restore a backup"
    return DamagedError(
        f"The ledger at {path} is damaged: {detail}",
        f"run horkos ledger check for details, then {restore} or export what's readable with "
        "horkos ledger export.",
    )


def read_error(path: Path, error: sqlite3.DatabaseError) -> LedgerError:
    """What an error from SQLite reading the ledger means. Only SQLITE_CORRUPT is damage: an
    I/O error, a lock held elsewhere or a full disk can pass, so it says to try again."""
    code: int = getattr(error, "sqlite_errorcode", -1)
    if code & 0xFF == sqlite3.SQLITE_NOTADB:
        return LedgerError(
            f"{path} isn't a ledger: {error}.", "check the path.", code="ledger.not-a-ledger"
        )
    if code & 0xFF == sqlite3.SQLITE_CORRUPT:
        return damaged(path, f"SQLite can't read it: {error}.")
    name: str = getattr(error, "sqlite_errorname", "no SQLite error code")
    return LedgerError(
        f"Can't read the ledger at {path}: {error} ({name}).",
        "check that no other program holds it open and that the disk is sound, then try again.",
        code="ledger.cant-open",
    )


def quick_check(connection: sqlite3.Connection, path: Path) -> None:
    """Raise LedgerError unless `PRAGMA quick_check` finds the file sound: DamagedError when
    it's damaged."""
    try:
        rows: list[tuple[str]] = connection.execute("PRAGMA quick_check").fetchall()
    except sqlite3.DatabaseError as error:
        raise read_error(path, error) from error
    if rows != OK:
        more = f", and {len(rows) - 1} more" if len(rows) > 1 else ""
        raise damaged(path, f"SQLite's quick check found {rows[0][0]!r}{more}.")


def normalized(sql: str) -> str:
    """A definition with its comments and spacing taken out, to compare two of them."""
    text = SPACE.sub(" ", COMMENT.sub(" ", sql)).replace(" IF NOT EXISTS ", " ")
    return AROUND.sub(r"\1", text).strip()


def definitions(connection: sqlite3.Connection) -> dict[tuple[str, str], str]:
    """Every table, index, trigger and view, by type and name, normalized."""
    rows: list[tuple[str, str, str]] = connection.execute(DEFINITIONS).fetchall()
    return {(kind, name): normalized(sql) for kind, name, sql in rows}


def expected_definitions() -> dict[tuple[str, str], str]:
    """What schema.sql defines, read from a database made from it in memory."""
    connection = sqlite3.connect(":memory:", autocommit=True)
    try:
        connection.executescript(layout.schema_text())
        return definitions(connection)
    finally:
        connection.close()


def full_check(path: Path) -> list[Finding]:
    """Every problem with the ledger at `path`, read-only. [] when it passes every check."""
    connection = open_reader(path)
    findings: list[Finding] = []
    try:
        try:
            rows: list[tuple[str]] = connection.execute("PRAGMA integrity_check").fetchall()
        except sqlite3.DatabaseError as error:
            # SQLite's check gave up: say which events can still be read, one at a time.
            what = f"SQLite's integrity check stopped: {error}."
            return [Finding(what, "integrity_check"), *_unreadable(connection)]
        findings += [Finding(row[0], "integrity_check") for row in rows if rows != OK]
        version_finding = _check_version(layout.user_version(connection))
        if version_finding is not None:
            return [*findings, version_finding]
        found = definitions(connection)
        findings += _check_definitions(found)
        if ("table", "events") in found and ("table", "sequences") in found:
            findings += _check_events(connection) + _check_sequences(connection)
    except sqlite3.DatabaseError as error:
        findings.append(Finding(f"SQLite can't read the file: {error}.", "the whole file"))
    finally:
        connection.close()
    return findings


def _unreadable(connection: sqlite3.Connection) -> list[Finding]:
    """The events that can't be read, in runs of seqs, when the table's last seq can be."""
    last: tuple[int | None] = connection.execute("SELECT max(seq) FROM events").fetchone()
    lost = [found for found in one_by_one(connection, 0, last[0] or 0) if isinstance(found, int)]
    return [Finding("These events can't be read.", describe([run])) for run in seq_ranges(lost)]


def _check_version(version: int) -> Finding | None:
    current = layout.SCHEMA_VERSION
    if version < 1 or version > current:
        return Finding(
            f"The schema version is {version}; this Horkos reads 1 to {current}.", "user_version"
        )
    if version < current:
        return Finding(
            f"The ledger is version {version}, older than this Horkos's {current}, so its "
            "tables, triggers, indexes and views can't be compared: run horkos ledger migrate.",
            "user_version",
        )
    return None


def _check_definitions(found: dict[tuple[str, str], str]) -> list[Finding]:
    expected = expected_definitions()
    findings: list[Finding] = []
    for (kind, name), sql in expected.items():
        if (kind, name) not in found:
            findings.append(Finding(f"The {kind} {name} is missing.", f"{kind} {name}"))
        elif found[kind, name] != sql:
            what = f"The {kind} {name} isn't as schema.sql defines it."
            findings.append(Finding(what, f"{kind} {name}"))
    for kind, name in sorted(found.keys() - expected.keys()):
        what = f"The {kind} {name} isn't part of the ledger's schema."
        findings.append(Finding(what, f"{kind} {name}"))
    return findings


def _check_events(connection: sqlite3.Connection) -> list[Finding]:
    findings: list[Finding] = []
    cursor = connection.execute(EVENTS)
    last_seq, last_time = 0, 0
    while rows := cursor.fetchmany(BATCH):
        batch: list[tuple[int, int, str | None]] = rows
        for seq, time, kind in batch:
            if seq != last_seq + 1:
                what = f"The events between seq {last_seq} and seq {seq} are missing."
                findings.append(Finding(what, f"seq {seq}"))
            if time < last_time:
                what = "Its time is earlier than an event before it."
                findings.append(Finding(what, f"seq {seq}"))
            if kind != "object":
                findings.append(Finding("Its payload isn't a JSON object.", f"seq {seq}"))
            last_seq, last_time = seq, max(last_time, time)
    cursor = connection.execute(REPEATED_KEYS)
    while rows := cursor.fetchmany(BATCH):
        keys: list[tuple[str, int]] = rows
        for key, count in keys:
            findings.append(Finding(f"{count} events have this key.", f"key {key}"))
    return findings


def _check_sequences(connection: sqlite3.Connection) -> list[Finding]:
    rows: list[tuple[str, object]] = connection.execute(BAD_SEQUENCES).fetchall()
    return [
        Finding(f"Its last number is {last!r}, not a whole number from 1.", f"sequence {name}")
        for name, last in rows
    ]
