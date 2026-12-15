"""start_books: the room server's three books, started in order from the ledger; and ServeError,
why the server can't start.

Rooms come first, since files and threads check their events against the room book; then the
files, which open the file store in the state folder and sweep it (horkos.files.start); then the
threads, whose posts read the file book to check their attachments, so the thread service is
built with the file service already there. Thread replay reads no message and no file, so this
order changes nothing else. Horkos never guesses a room's, a thread's or a file's state: an
impossible history, a ledger that can't be read, or a files folder whose paths Windows can't hold
stops the start with a ServeError carrying the problem's own words, fix and code.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from horkos.config import LoadedConfig
from horkos.files import FileService, start_files
from horkos.json_data import JsonData
from horkos.ledger import Clock, LedgerError, LedgerStore
from horkos.output import ExitCode
from horkos.rooms import ReplayError, RoomService, start_rooms
from horkos.state.paths import PathTooLong
from horkos.threads import Settings, ThreadService, start_threads


class ServeError(Exception):
    """Why the server can't start, what to do about it, its code in horkos.errors, and the exit
    code. `detail` lines go under the error; `data` goes into the --json document. `error_id` is
    set once run_server has logged it, for the command to show."""

    def __init__(
        self,
        what: str,
        fix: str,
        *,
        code: str,
        exit_code: ExitCode = ExitCode.CONFIG,
        detail: tuple[str, ...] = (),
        data: Mapping[str, JsonData] | None = None,
    ) -> None:
        super().__init__(what)
        self.what, self.fix, self.code, self.exit_code = what, fix, code, exit_code
        self.detail, self.data = detail, dict(data or {})
        self.error_id = ""


@dataclass(frozen=True, slots=True)
class Books:
    rooms: RoomService
    threads: ThreadService
    files: FileService


def start_books(store: LedgerStore, loaded: LoadedConfig, state_folder: Path,
                clock: Clock) -> Books:  # fmt: skip
    """The three services, each with its book read from `store`. The state lock must be held.
    On a ServeError the ledger is closed."""
    config = loaded.config
    try:  # Threads' and files' ReplayError are kinds of the rooms'.
        rooms = start_rooms(store, config.rooms, clock)
        files = start_files(store, rooms, config.files, state_folder)
        threads = start_threads(store, rooms, Settings.of(config), clock, lambda: files.book)
    except (ReplayError, LedgerError, PathTooLong) as error:
        store.close()
        failed = ExitCode.FAILED
        raise ServeError(error.what, error.fix, code=error.code, exit_code=failed) from error
    return Books(rooms, threads, files)
