"""The server's state folder: where it is, and the lock the server holds on it for its whole life.

run_server works out the folder (locate), takes its lock before the ledger is opened (claim_state),
and records in server.json where it listens once it does (recording). The lock is released last,
after the ledger is closed and the socket removed, and on every failed start too, since
claim_state is a context manager. A forced exit (a second Ctrl+C) and a crash leave the release to
the OS, which drops the lock with the process; the server.json left behind is overwritten by the
next server. See horkos.state and docs/reference/state-folder.md.
"""

import logging
from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path

from horkos.config import LoadedConfig
from horkos.output import ExitCode
from horkos.server.context import ServeError
from horkos.state import (
    SERVER,
    NoStateFolder,
    StateLocation,
    StateLock,
    StateLocked,
    network_warning,
    state_folder_for,
)

LOG = logging.getLogger("horkos.server")


def locate(loaded: LoadedConfig, ledger: Path | None, home: Path) -> StateLocation:
    """The state folder and the ledger: the folder of `ledger`, or paths.state."""
    try:
        return state_folder_for(loaded, ledger, home=home)
    except NoStateFolder:
        raise ServeError(
            "No state folder for the ledger: paths.state isn't set.",
            "set paths.state in horkos.yaml, or pass the ledger file with --ledger PATH. "
            "This version of Horkos has no standard state folder for your system yet.",
        ) from None


@contextmanager
def claim_state(folder: Path) -> Generator[StateLock]:
    """The state folder, made owner-only (0700) if it's missing, and its lock, held for the
    server until the block ends, however it ends. Refused, with exit 4, when another process
    holds it: before the ledger is opened, so nothing is migrated beside another writer."""
    try:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock = StateLock.acquire(folder, SERVER)
    except StateLocked as locked:
        detail = (locked.detail,) if locked.detail else ()
        data = {"holder": locked.holder_data()}
        raise ServeError(locked.what, locked.fix, ExitCode.REFUSED, detail, data) from None
    except OSError as error:
        what = f"Can't lock the state folder {folder}: {error.strerror or error}."
        raise ServeError(what, "check that you can write to the folder.", ExitCode.FAILED) from None
    with lock:
        if (warning := network_warning(folder)) is not None:
            LOG.warning(warning)
        yield lock


def recording(
    lock: StateLock, on_ready: Callable[[tuple[str, ...]], None]
) -> Callable[[tuple[str, ...]], None]:
    """`on_ready`, after writing where the server listens into server.json. A failed write is
    logged and the server goes on: server.json only explains, the lock decides."""

    def ready(where: tuple[str, ...]) -> None:
        try:
            lock.listening(where)
        except OSError as error:
            LOG.warning("Can't write server.json", extra={"fields": {"error": str(error)}})
        on_ready(where)

    return ready
