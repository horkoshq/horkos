"""The log files: `<state folder>/logs/horkos-<UTC start>-<pid>.jsonl`, rotated without renames.

The folder is made owner-only (0700 on POSIX), each file 0600. A process writes its own segment
until it reaches logging.max_file_mb, then starts a new one; every segment begins with the
start-up record (server.starting, or command.started for a command), copied with
`"repeated": true` in its fields, so any one file stands alone in a bug report. After each new
segment, prune.py deletes old ones. Only the server deletes: a command appends its own segment
and leaves the rest alone, as it may run without the config that sets the caps.

Why no renames: rotation that renames, as RotatingFileHandler does ("it is closed and renamed to
app.log.1"), fails on Windows while any other process has the file open, a `horkos logs --follow`
or an editor: "under Windows open log files cannot be moved or renamed". A rename needs delete
access, and "Otherwise, no process can open the file or device if it requests delete access"
unless every open handle passed FILE_SHARE_DELETE, which Python's open() doesn't. So segments are
never renamed: the writer never needs delete access to a file a reader holds. Deleting an old
segment a reader holds open can fail there: see prune.py. Sources, checked 13 Dec 2026:
https://docs.python.org/3/library/logging.handlers.html and
https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew
"""

import json
import logging
import os
import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from horkos.logs.events import strict
from horkos.logs.prune import Caps, prune
from horkos.logs.record import structured

STAMP = "%Y-%m-%dT%H-%M-%S.%fZ"
HEADERS = ("server.starting", "command.started")
FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND | getattr(os, "O_BINARY", 0)


def make_folder(folder: Path) -> Path:
    """The logs folder, made owner-only if it's missing, and made so again if it isn't."""
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if sys.platform != "win32":  # Windows ignores the mode: the profile folder's ACLs apply.
        folder.chmod(0o700)
    return folder


class SegmentFiles(logging.Handler):
    """Writes each record as a JSON line to this process's segment. Runs on the log thread."""

    def __init__(
        self,
        folder: Path,
        caps: Caps,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        *,
        prune: bool = True,
    ) -> None:
        super().__init__()
        self.folder, self.caps, self.now, self.pruning = make_folder(folder), caps, now, prune
        self.path: Path | None = None
        self._fd: int | None = None
        self._size = 0
        self._header: dict[str, object] | None = None

    def emit(self, record: logging.LogRecord) -> None:
        try:
            line = structured(record)
            if self._header is None and line.get("event") in HEADERS:
                self._header = line
            data = (json.dumps(line, ensure_ascii=True, separators=(",", ":")) + "\n").encode()
            if self._fd is None:
                self._start(repeat=False)
            elif self._full(len(data)):
                self._start(repeat=True)
            assert self._fd is not None  # noqa: S101 - _start opened it.
            self._size += os.write(self._fd, data)
        except (OSError, TypeError, ValueError):
            self.handleError(record)

    def handleError(self, record: logging.LogRecord) -> None:  # noqa: N802 - logging's name
        """A failed write is dropped: logging never stops or floods the server. In the tests
        (HORKOS_LOG_STRICT=1) it's raised, and the writer keeps it in its failures."""
        if strict():
            raise  # logging calls handleError inside the except block of emit.

    def _full(self, more: int) -> bool:
        assert self._fd is not None  # noqa: S101 - only called with a segment open.
        gone = sys.platform != "win32" and os.fstat(self._fd).st_nlink == 0  # Deleted under us.
        return gone or (self._size > 0 and self._size + more > self.caps.max_file_bytes)

    def _start(self, *, repeat: bool) -> None:
        self.close_segment()
        start = self.now()
        while True:
            path = self.folder / f"horkos-{start.strftime(STAMP)}-{os.getpid()}.jsonl"
            try:
                self._fd = os.open(path, FLAGS, 0o600)
                break
            except FileExistsError:  # Two segments in one microsecond: take the next one.
                start += timedelta(microseconds=1)
        self.path, self._size = path, 0
        if repeat and self._header is not None:
            copy = {**self._header, "fields": {**_fields(self._header), "repeated": True}}
            self._size += os.write(
                self._fd, (json.dumps(copy, separators=(",", ":")) + "\n").encode()
            )
        if self.pruning:
            prune(self.folder, self.caps, self.now(), path)

    def close_segment(self) -> None:
        if self._fd is not None:
            fd, self._fd = self._fd, None
            os.close(fd)

    def close(self) -> None:
        self.close_segment()
        super().close()


def _fields(line: dict[str, object]) -> dict[str, object]:
    found = line.get("fields")
    return dict(found) if isinstance(found, dict) else {}  # pyright: ignore[reportUnknownArgumentType]
