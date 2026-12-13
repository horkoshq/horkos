"""Opening a ledger file: the one writer connection, read-only readers, and the version check.

Every connection is opened from a `file:` URI, so a path with spaces or non-ASCII letters works
on every system, and the mode says what it may do: `rwc` creates the file, `rw` only opens it,
`ro` only reads. Connections run in SQLite's own autocommit mode (Python 3.12's
`autocommit=True`), so the sqlite3 module never opens a transaction behind our back: the store
writes `BEGIN IMMEDIATE` and `COMMIT` itself.

Sources, checked 12 Dec 2026:
- https://docs.python.org/3.12/library/sqlite3.html and /3.13/: `autocommit`, URIs with
  `mode=ro`, `check_same_thread`, `cached_statements` (128 by default).
- https://www.sqlite.org/pragma.html: `journal_mode`, `synchronous`, `busy_timeout`,
  `journal_size_limit`, `query_only`, `optimize`.
- https://www.sqlite.org/wal.html: readers never block the writer, and a read-only connection
  opens a WAL file when its folder is writable (3.22.0 and later).
- https://www.sqlite.org/vfs.html and https://www.sqlite.org/uri.html: on Windows, the default
  "win32" VFS's pathnames "max out at 1040 bytes", while "win32-longpath" is "like win32 except
  that pathnames can be up to 65534 bytes", chosen with `vfs=` in the URI. A ledger whose files'
  paths pass Windows' MAX_PATH, which horkos.state.paths allows only with long paths on, opens
  through win32-longpath.
"""

import sqlite3
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from horkos.ledger.errors import LedgerError
from horkos.state.paths import FILE_LIMIT, LONGEST_SUFFIX

MIN_SQLITE = (3, 38, 0)
"""STRICT tables came in 3.37.0, and the JSON functions were built in from 3.38.0."""

BUSY_TIMEOUT_MS = 5_000
"""How long a connection waits for a lock before it gives up."""

JOURNAL_SIZE_LIMIT = 64 * 1024 * 1024
"""After a checkpoint, the WAL file is cut back to at most this many bytes."""

# FULL syncs the WAL after every commit. With NORMAL, a commit in WAL mode "might roll back
# following a power loss or system crash": an audit ledger can't lose a recorded event that way.
WRITER_PRAGMAS = (
    "PRAGMA journal_mode = WAL",
    "PRAGMA synchronous = FULL",
    f"PRAGMA journal_size_limit = {JOURNAL_SIZE_LIMIT}",
    "PRAGMA foreign_keys = OFF",
)
READER_PRAGMAS = (f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}", "PRAGMA query_only = ON")

type Mode = Literal["rwc", "rw", "ro"]


def check_sqlite_version(found: str | None = None) -> None:
    """Raise LedgerError when the SQLite that Python uses is older than the ledger needs."""
    found = found or sqlite3.sqlite_version
    numbers = tuple(int(part) for part in found.split(".")[:3])
    if numbers < MIN_SQLITE:
        needed = ".".join(str(part) for part in MIN_SQLITE)
        raise LedgerError(
            f"The ledger needs SQLite {needed} or later, and this Python has SQLite {found}.",
            "use a Python built with a newer SQLite, such as one installed by uv or python.org.",
            code="ledger.sqlite-too-old",
        )


def file_uri(path: Path, mode: Mode, platform: str = sys.platform) -> str:
    """The `file:` URI that opens `path` in `mode`. as_uri() escapes spaces, `?` and `#`. On
    Windows, a path whose WAL or journal would pass MAX_PATH takes the win32-longpath VFS."""
    uri = f"{path.absolute().as_uri()}?mode={mode}"
    longest = len(str(path.absolute())) + len(LONGEST_SUFFIX)
    return f"{uri}&vfs=win32-longpath" if platform == "win32" and longest > FILE_LIMIT else uri


def _connect(path: Path, mode: Mode) -> sqlite3.Connection:
    check_sqlite_version()
    try:
        # The store serializes every use with its own lock, so any thread may use it.
        return sqlite3.connect(
            file_uri(path, mode),
            uri=True,
            autocommit=True,
            check_same_thread=False,
            timeout=BUSY_TIMEOUT_MS / 1000,
        )
    except sqlite3.OperationalError as error:
        raise LedgerError(
            f"Can't open the ledger at {path}: {error}.",
            "check that the file and its folder exist and that you can read them.",
            code="ledger.cant-open",
        ) from error


def _run(connection: sqlite3.Connection, pragmas: tuple[str, ...], path: Path) -> None:
    try:
        for pragma in pragmas:
            connection.execute(pragma)
    except sqlite3.DatabaseError as error:
        connection.close()
        raise LedgerError(
            f"Can't open the ledger at {path}: {error}.",
            "check that no other program holds it open, and that the disk is sound.",
            code="ledger.cant-open",
        ) from error


def open_writer(
    path: Path, *, create: bool, check: Callable[[sqlite3.Connection, Path], None]
) -> sqlite3.Connection:
    """The writer connection, in WAL mode, synced on every commit. `check` runs before any
    pragma that could write to the file, such as the switch to WAL mode."""
    connection = _connect(path, "rwc" if create else "rw")
    _run(connection, (f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}",), path)
    try:
        check(connection, path)
    except BaseException:
        connection.close()
        raise
    _run(connection, WRITER_PRAGMAS, path)
    return connection


def open_reader(path: Path) -> sqlite3.Connection:
    """A connection that can only read: the file is opened read-only, and query_only is on."""
    if not path.is_file():
        raise LedgerError(
            f"There's no ledger at {path}.",
            "check the path to the ledger file.",
            code="ledger.missing",
        )
    connection = _connect(path, "ro")
    _run(connection, READER_PRAGMAS, path)
    return connection


def close_writer(connection: sqlite3.Connection) -> None:
    """Close the writer, running PRAGMA optimize first, as SQLite advises."""
    try:
        connection.execute("PRAGMA optimize")
    finally:
        connection.close()
