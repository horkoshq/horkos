"""Holder: who holds a state folder's lock, as server.json in that folder says.

The lock decides; this file only explains. Whoever takes the lock writes server.json right after:
its purpose ("server", or a command's name such as "ledger migrate"), process id, start time in
UTC, Horkos version and host name, and, for the server, where it listens once its listeners are
up. A second start reads it to say who's in the way, and later the CLI and the desktop app read it
to find the server (P1.1-7, P3.3-2, P4.12-1); on Windows, horkos stop finds its stop event here. It
never holds a secret: the access token that comes with P1.1-7 lives in a file of its own.

It's written atomically, so a reader never sees half of it: a temporary file in the same folder,
owner-only (0600), then os.replace(), which is atomic, "a POSIX requirement" (source, checked 12
Dec 2026: https://docs.python.org/3/library/os.html#os.replace). It's read tolerantly: a missing,
partial, malformed or foreign file gives None, never a crash.

A server.json with no live lock behind it is what a crashed holder leaves. It's never trusted
alone, and the next holder simply overwrites it: to know whether a server runs, ask
running_server(), which checks the lock first.
"""

import contextlib
import json
import os
import socket
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from horkos import __version__
from horkos.json_data import JsonData
from horkos.state.paths import state_path

HOLDER_NAME = "server.json"
SERVER = "server"
"""The purpose the room server holds the lock with. Commands hold it with their own name."""


@dataclass(frozen=True, slots=True)
class Holder:
    """Who holds a state folder's lock, and since when."""

    purpose: str
    """`server`, or the name of the command holding it, such as "ledger migrate"."""
    pid: int
    started: datetime
    """When it took the lock, in UTC, to the second."""
    version: str
    """The holder's Horkos version."""
    host: str
    """The host it runs on."""
    listening: tuple[str, ...] = ()
    """For the server, each URL or socket path it listens on, once it does."""
    stop_event: str = ""
    """For the server on Windows, the named event that asks it to stop. Empty elsewhere."""

    @classmethod
    def now(cls, purpose: str) -> "Holder":
        """This process, holding the lock for `purpose` from now."""
        started = datetime.now(UTC).replace(microsecond=0)
        return cls(purpose, os.getpid(), started, __version__, socket.gethostname())

    def data(self) -> dict[str, JsonData]:
        """The fields as server.json and --json write them."""
        return {
            "purpose": self.purpose,
            "pid": self.pid,
            "started": self.started.isoformat().replace("+00:00", "Z"),
            "version": self.version,
            "host": self.host,
            "listening": list(self.listening),
            **({"stop_event": self.stop_event} if self.stop_event else {}),
        }


def parse_holder(data: object) -> Holder | None:
    """The Holder in `data`, as json.loads read it, or None unless every field is right."""
    if not isinstance(data, dict):
        return None
    fields: dict[str, object] = data  # pyright: ignore[reportUnknownVariableType]
    purpose, pid, started = fields.get("purpose"), fields.get("pid"), fields.get("started")
    version, host, listening = fields.get("version"), fields.get("host"), fields.get("listening")
    stop_event = fields.get("stop_event", "")
    texts = (purpose, started, version, host, stop_event)
    if not all(isinstance(each, str) for each in texts) or type(pid) is not int:
        return None
    where: list[object] = listening if isinstance(listening, list) else [None]  # pyright: ignore
    if not all(isinstance(each, str) for each in where):
        return None
    try:
        moment = datetime.fromisoformat(str(started))
    except ValueError:
        return None
    if moment.tzinfo is None:
        return None
    return Holder(str(purpose), pid, moment.astimezone(UTC), str(version), str(host),
                  tuple(str(each) for each in where), str(stop_event))  # fmt: skip


def read_holder(state_folder: Path) -> Holder | None:
    """What server.json in `state_folder` says, or None when it's missing or unreadable."""
    try:
        text = state_path(state_folder, HOLDER_NAME).read_text(encoding="utf-8")
        return parse_holder(json.loads(text))
    except (OSError, ValueError, RecursionError):
        return None


def write_holder(state_folder: Path, holder: Holder) -> None:
    """Write `holder` to server.json in `state_folder`. Only the lock's holder does: no race."""
    write_private(state_path(state_folder, HOLDER_NAME), json.dumps(holder.data(), indent=2) + "\n")


def write_private(target: Path, text: str) -> None:
    """Write `text` to `target` atomically and owner-only, as the module docstring says: server.json
    here, project.json in horkos.state.projects."""
    # mkstemp makes the file 0600 and its descriptor non-inheritable.
    handle, temporary = tempfile.mkstemp(".tmp", f".{target.name}.", target.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        replace_atomically(temporary, target)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(temporary)
        raise


def replace_atomically(source: str, target: Path, tries: int = 20) -> None:
    """os.replace(), retried for a second on Windows, where it fails while a reader has the
    target open. POSIX lets a reader keep the old file and goes ahead at once."""
    for attempt in range(tries):  # pragma: no branch - the last try raises.
        try:
            os.replace(source, target)
            return
        except PermissionError:  # pragma: no cover - Windows only, covered by CI there
            if sys.platform != "win32" or attempt == tries - 1:
                raise
            time.sleep(0.05)


def remove_holder(state_folder: Path) -> None:
    """Remove server.json, if it's there. A file that can't be removed is left: the next holder
    overwrites it, and nothing trusts it without the lock."""
    with contextlib.suppress(OSError):
        state_path(state_folder, HOLDER_NAME).unlink()
