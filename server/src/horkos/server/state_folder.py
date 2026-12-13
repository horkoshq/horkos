"""The server's state folder: where it is, and the lock the server holds on it for its whole life.

run_server works out the folder (locate), takes its lock before the ledger is opened (claim_state),
and records in server.json where it listens once it does (recording) and, on Windows, its stop
event (record). The lock is released last,
after the ledger is closed and the socket removed, and on every failed start too, since
claim_state is a context manager. A forced exit (a second Ctrl+C) and a crash leave the release to
the OS, which drops the lock with the process; the server.json left behind is overwritten by the
next server. See horkos.state and docs/reference/state-folder.md.
"""

from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path

from horkos.config import CONFIG_NAME, LoadedConfig
from horkos.logs import event
from horkos.output import ExitCode
from horkos.server.context import ServeError
from horkos.state import (
    SERVER,
    PathTooLong,
    StateLocation,
    StateLock,
    StateLocked,
    network_warning,
    state_folder_for,
)


def locate(loaded: LoadedConfig, ledger: Path | None, home: Path) -> StateLocation:
    """The state folder and the ledger, by the one rule: the folder of `ledger`, paths.state, or
    the project's standard state folder, made if it's missing."""
    try:
        return state_folder_for(loaded, ledger, home=home)
    except PathTooLong as error:
        raise ServeError(error.what, error.fix, code=error.code) from error
    except OSError as error:
        what = f"Can't make the project's state folder: {error.strerror or error}."
        fix = f"check that you can write to its folder, or set paths.state in {CONFIG_NAME}."
        raise ServeError(
            what, fix, code="state.cant-make-folder", exit_code=ExitCode.FAILED
        ) from error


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
        raise ServeError(
            locked.what, locked.fix, code=locked.code, exit_code=ExitCode.REFUSED,
            detail=detail, data=data,
        ) from locked  # fmt: skip
    except OSError as error:
        what = f"Can't lock the state folder {folder}: {error.strerror or error}."
        fix = "check that you can write to the folder."
        raise ServeError(what, fix, code="state.cant-lock", exit_code=ExitCode.FAILED) from error
    with lock:
        if (warning := network_warning(folder)) is not None:
            event("server.state_on_network", warning, folder=folder)
        yield lock


def recording(
    lock: StateLock, on_ready: Callable[[tuple[str, ...]], None]
) -> Callable[[tuple[str, ...]], None]:
    """`on_ready`, after writing where the server listens into server.json. A failed write is
    logged and the server goes on: server.json only explains, the lock decides."""

    def ready(where: tuple[str, ...]) -> None:
        record(lock, listening=where)
        on_ready(where)

    return ready


def record(lock: StateLock, **changes: str | tuple[str, ...]) -> None:
    """Record `changes` in server.json. A failed write is logged and the server goes on:
    server.json only explains, the lock decides."""
    try:
        lock.record(**changes)
    except OSError as error:
        event(
            "server.record_failed",
            f"Can't write server.json in {lock.folder}: {error.strerror or error}. The server "
            "goes on: the lock, not server.json, keeps a second server out.",
            error=error.strerror or str(error),
        )
