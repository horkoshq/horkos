"""Which ledger file a command uses: --ledger, or ledger.db in the project's state folder, by the
one rule in horkos.state that horkos serve uses too. And hold_state, for the command that writes.

With no --ledger and no paths.state, the state folder is the project's standard one, found by the
folder that holds horkos.yaml, and made the first time. The commands that only read take no lock,
so they work beside a running server; horkos ledger migrate takes the state folder's lock through
hold_state.
"""

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, NoReturn

import typer

from horkos.config import (
    CONFIG_NAME,
    CONFIG_VARIABLE,
    ConfigLoadError,
    load_config,
)
from horkos.ledger import LedgerError, LedgerReader
from horkos.output import Console, ExitCode, stop
from horkos.state import (
    LEDGER_NAME,
    PathTooLong,
    StateLocation,
    StateLock,
    StateLocked,
    state_folder_for,
)

LedgerOption = Annotated[
    Path | None,
    typer.Option(
        "--ledger",
        help=f"The ledger file to read. Without it, {LEDGER_NAME} in the project's state folder: "
        "paths.state, or the standard state folder for this system.",
        show_default=False,
    ),
]


ConfigOption = Annotated[
    Path | None,
    typer.Option(
        "--config",
        help=f"The project's {CONFIG_NAME}. Without it, the file {CONFIG_VARIABLE} names, or "
        f"else the first {CONFIG_NAME} in the current folder or a folder above it.",
        show_default=False,
    ),
]


def _no_location(out: Console, why: str) -> NoReturn:
    out.fail(
        f"No ledger to read: {why}.",
        f"pass the ledger file with --ledger PATH, or run the command in your project's folder, "
        f"or name its {CONFIG_NAME} with --config.",
        ExitCode.USAGE,
        error_code="ledger.missing",
    )


def ledger_location(out: Console, ledger: Path | None, config: Path | None) -> StateLocation:
    """The state folder and ledger file: the folder of `ledger`, or paths.state from horkos.yaml,
    which is read only when there's no `ledger`."""
    loaded = None
    if ledger is None:
        try:
            loaded = load_config(config)
        except ConfigLoadError as error:
            if config is None and any(p.code == "config_not_found" for p in error.problems):
                _no_location(out, f"no --ledger was given and no {CONFIG_NAME} was found")
            count = len(error.problems)
            out.fail(
                f"{CONFIG_NAME} has {count} problem{'' if count == 1 else 's'}, so the ledger's "
                "folder isn't known.",
                f"run horkos config validate to see {'it' if count == 1 else 'them'}, or pass "
                "--ledger PATH.",
                ExitCode.CONFIG,
                error_code=error.code,
            )
    try:
        return state_folder_for(loaded, ledger, home=Path.home())
    except PathTooLong as error:
        out.fail(error.what, error.fix, ExitCode.CONFIG, error_code=error.code)
    except OSError as error:
        out.fail(
            f"Can't make the project's state folder: {error.strerror or error}.",
            f"check that you can write to its folder, or set paths.state in {CONFIG_NAME}.",
            error_code="state.cant-make-folder",
        )


def ledger_path(out: Console, ledger: Path | None, config: Path | None) -> Path:
    """The ledger file to read: `ledger`, or ledger.db in the project's state folder."""
    return ledger_location(out, ledger, config).ledger


@contextmanager
def hold_state(out: Console, where: StateLocation, purpose: str) -> Generator[None]:
    """Hold the state folder's lock for `purpose`, such as "ledger migrate", until the block
    ends, however it ends. While a server or another command holds it, stop with who does and
    exit 4, REFUSED; with --json, the holder's fields are in the document."""
    try:
        lock = StateLock.acquire(where.folder, purpose)
    except StateLocked as locked:
        result = {"ok": False, "ledger": str(where.ledger), "holder": locked.holder_data()}
        detail = [locked.detail] if locked.detail else []
        stop(out, result, locked.what, locked.fix, ExitCode.REFUSED, detail, error_code=locked.code)
    except OSError as error:
        out.fail(
            f"Can't lock the state folder {where.folder}: {error.strerror or error}.",
            "check that you can write to the ledger's folder.",
            error_code="state.cant-lock",
        )
    with lock:
        yield


@contextmanager
def open_ledger(out: Console, ledger: Path | None, config: Path | None) -> Generator[LedgerReader]:
    """A read-only reader on the ledger, closed afterwards. An error opening or reading it, such
    as a damaged file, ends the command with the error and its fix, and exit 1."""
    path = ledger_path(out, ledger, config)
    if not path.is_file():
        out.fail(
            f"There's no ledger at {path}.",
            f"check --ledger, or paths.state in {CONFIG_NAME}. Run horkos state path to see "
            "which folder Horkos reads, and why.",
            error_code="ledger.missing",
        )
    try:
        with LedgerReader.open(path) as reader:
            yield reader
    except LedgerError as error:
        out.fail(
            error.what, error.fix or "check the path to the ledger file.", error_code=error.code
        )
