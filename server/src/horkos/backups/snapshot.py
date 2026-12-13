"""The ledger's consistent copy: what goes into a backup as state/ledger.db.

**Online backup, not VACUUM INTO.** Both give a consistent snapshot. The online backup API copies
every page in one step from a read-only connection: "Every call to sqlite3_backup_step() obtains a
shared lock on the source database that lasts for the duration of the sqlite3_backup_step() call",
so one step is one read transaction, one moment, and "a bit-wise identical copy of the source
database as it was when the copying commenced". In WAL mode "readers do not block writers", so the
server's appends never wait for it, and with a single step there's no later step for a change to
restart. VACUUM INTO would rebuild the file smaller, but syncs its output only when the source's
synchronous setting says to, rebuilds rather than copies, and needs its output not to exist. The
online backup is also what horkos.ledger.backup uses before a migration: one method, proven.
Python's Connection.backup with pages=-1, the default, copies "the entire database ... in a single
step" and "Works even if the database is being accessed by other clients".

The copy is then switched to the rollback journal, so it's one file with no -wal or -shm, and
checked with integrity_check before it's added: a damaged ledger is never backed up as sound. It's
a work file, never synced: the archive it goes into is.

Sources, checked 13 Dec 2026: https://www.sqlite.org/backup.html,
https://www.sqlite.org/c3ref/backup_finish.html, https://www.sqlite.org/wal.html,
https://www.sqlite.org/lang_vacuum.html#vacuuminto and
https://docs.python.org/3.13/library/sqlite3.html#sqlite3.Connection.backup
"""

import hashlib
import sqlite3
from pathlib import Path

from horkos.backups.disk import new_private
from horkos.backups.errors import BackupError
from horkos.backups.manifest import LedgerFacts
from horkos.ledger import SCHEMA_VERSION, LedgerError, full_check
from horkos.ledger.connect import file_uri, open_reader
from horkos.ledger.layout import ledger_version

FACTS = "SELECT count(*), coalesce(min(seq), 0), coalesce(max(seq), 0), max(time) FROM events"


def take(ledger: Path, target: Path) -> tuple[int, str]:
    """Copy the ledger at `ledger` to `target`, a new owner-only file in the work folder, check
    it, and return its size and SHA-256. The archive made from it is what's synced. Raises
    LedgerError or BackupError; `target` may then be left in the work folder, removed whole."""
    source = open_reader(ledger)
    try:
        new_private(target).close()
        copy = sqlite3.connect(file_uri(target, "rw"), uri=True, autocommit=True)
        try:
            copy.execute("PRAGMA synchronous = OFF")  # A work copy: the archive is synced.
            source.backup(copy)
            copy.execute("PRAGMA journal_mode = DELETE")
        finally:
            copy.close()
    except sqlite3.Error as error:
        raise LedgerError(
            f"Can't copy the ledger at {ledger}: {error}.", code="ledger.cant-open"
        ) from error
    finally:
        source.close()
    if problems := integrity(target):
        raise BackupError(
            f"The ledger at {ledger} is damaged, so it wasn't backed up: {problems[0]}",
            "run horkos ledger check for details. Nothing was changed.",
            code="backup.failed",
        )
    with target.open("rb") as file:
        return target.stat().st_size, hashlib.file_digest(file, "sha256").hexdigest()


def integrity(path: Path) -> list[str]:
    """What SQLite's integrity_check finds wrong with the file at `path`: [] when it's sound."""
    try:
        connection = open_reader(path)
    except LedgerError as error:
        return [error.what]
    try:
        rows: list[tuple[str]] = connection.execute("PRAGMA integrity_check").fetchall()
    except sqlite3.DatabaseError as error:
        return [f"SQLite can't read it: {error}."]
    finally:
        connection.close()
    return [] if rows == [("ok",)] else [row[0] for row in rows]


def read_facts(path: Path) -> LedgerFacts:
    """The schema version and the events' numbers of the ledger at `path`, read-only."""
    connection = open_reader(path)
    try:
        version = ledger_version(connection, path)
        count, first, last, time = connection.execute(FACTS).fetchone()
    except sqlite3.DatabaseError as error:
        raise LedgerError(
            f"Can't read the ledger at {path}: {error}.", code="ledger.cant-open"
        ) from error
    finally:
        connection.close()
    return LedgerFacts(version, count, first, last, time)


def ledger_problems(path: Path) -> list[str]:
    """Everything full_check finds, except that an older schema can't be compared: the server
    migrates an older ledger after a restore, as it does any other."""
    findings = full_check(path)
    older = (
        len(findings) == 1
        and findings[0].where == "user_version"
        and "older" in findings[0].what
        and read_facts(path).schema_version < SCHEMA_VERSION
    )
    return [] if older else [f"{each.what} ({each.where})" for each in findings]
