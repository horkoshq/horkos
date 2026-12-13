"""Backups: a consistent copy of the ledger, made before a migration changes it.

The copy goes through SQLite's online backup API, from a read-only connection, all pages in one
step: that step holds one read transaction, so the copy is a snapshot of one moment, even in WAL
mode with readers open. It's named ledger.db.v<N>.bak, or -2, -3 and on, never over another
backup. Then it's opened read-only and quick-checked, and a migration goes ahead only after that.

Sources, checked 12 Dec 2026:
- https://www.sqlite.org/backup.html and https://www.sqlite.org/c3ref/backup_finish.html: copying
  every page in one step gives a consistent snapshot; the destination's page size follows the
  source's.
- https://docs.python.org/3.13/library/sqlite3.html#sqlite3.Connection.backup: pages=-1, the
  default, copies the whole database in one step.
"""

import contextlib
import os
import sqlite3
import stat
from pathlib import Path

from horkos.backup_names import backup_path
from horkos.ledger.connect import file_uri, open_reader
from horkos.ledger.errors import LedgerError
from horkos.ledger.integrity import quick_check
from horkos.ledger.layout import ledger_version
from horkos.state.paths import BadName, state_path

PRIVATE = 0o600
"""The backup's permissions while it's written, before it's given the ledger's own."""


def _new_file(path: Path, version: int) -> Path:
    """A new, empty backup file, made with exclusive creation so no file is ever overwritten."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    while True:
        try:  # Every name made in a state folder works on every system: horkos.state.paths.
            target = state_path(path.parent, backup_path(path, version).name)
        except BadName as error:
            raise LedgerError(
                str(error),
                "rename the ledger file, then run this again.",
                code="ledger.backup-failed",
            ) from error
        try:
            os.close(os.open(target, flags, PRIVATE))
        except FileExistsError:  # Taken since backup_path looked: try the next number.
            continue
        return target


def _copy(source: sqlite3.Connection, target: Path) -> None:
    destination = sqlite3.connect(file_uri(target, "rw"), uri=True, autocommit=True)
    try:
        source.backup(destination)
        # The copy is one file: a backup in WAL mode would need its -wal and -shm files.
        destination.execute("PRAGMA journal_mode = DELETE")
    finally:
        destination.close()


def _verify(target: Path, version: int) -> None:
    """Raise LedgerError unless the backup reads as a sound ledger of `version`."""
    connection = open_reader(target)
    try:
        quick_check(connection, target)
        found = ledger_version(connection, target)
    finally:
        connection.close()
    if found != version:
        raise LedgerError(
            f"The backup at {target} is version {found}, not {version}.",
            code="ledger.backup-failed",
        )


def backup_ledger(path: Path, version: int) -> Path:
    """Copy the ledger at `path`, of schema `version`, beside it, check the copy, and return
    its path. Raises LedgerError, leaving no backup behind, when the copy or its check fails."""
    source = open_reader(path)
    target: Path | None = None
    try:
        target = _new_file(path, version)
        _copy(source, target)
        os.chmod(target, stat.S_IMODE(path.stat().st_mode))
        _verify(target, version)
    except BaseException as error:
        if target is not None:
            with contextlib.suppress(OSError):
                target.unlink()
        if target is None and isinstance(error, LedgerError):
            raise  # A name no system can hold: its own fix says what to do.
        if not isinstance(error, LedgerError | sqlite3.Error | OSError):
            raise
        raise LedgerError(
            f"Couldn't back up the ledger at {path}: {_reason(error)}",
            f"check that you can write to {path.parent} and that the disk has room, then try "
            "again. The ledger wasn't changed.",
            code="ledger.backup-failed",
        ) from error
    finally:
        source.close()
    return target


def _reason(error: LedgerError | sqlite3.Error | OSError) -> str:
    if isinstance(error, LedgerError):
        return error.what
    if isinstance(error, OSError):
        return f"{error.strerror or error}."
    return f"{error}."
