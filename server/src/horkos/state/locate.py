"""Where a command's state folder is, for the commands that name one: horkos state path and
attach, and horkos stop. It loads the config, applies the one rule in horkos.state.location, and
ends the command with what's wrong and the fix when it can't: as one JSON document with --json.
"""

from pathlib import Path
from typing import Annotated, NoReturn

import typer

from horkos.config import CONFIG_NAME, CONFIG_VARIABLE, ConfigLoadError, LoadedConfig, load_config
from horkos.config.commands import show_problems
from horkos.output import Console, ExitCode, failure_id
from horkos.state.location import StateLocation, state_folder_for
from horkos.state.paths import PathTooLong
from horkos.state.standard import standard_root

ConfigOption = Annotated[
    Path | None,
    typer.Option(
        "--config",
        help=f"The project's {CONFIG_NAME}. Without it, the file {CONFIG_VARIABLE} names, or else "
        f"the first {CONFIG_NAME} in the current folder or a folder above it.",
        show_default=False,
    ),
]
LedgerOption = Annotated[
    Path | None,
    typer.Option(
        "--ledger",
        help="The ledger file. Without it, ledger.db in the project's state folder: paths.state, "
        "or the standard state folder for this system.",
        show_default=False,
    ),
]


def fail(
    out: Console, what: str, fix: str, code: ExitCode = ExitCode.FAILED, *, error_code: str
) -> NoReturn:
    """End the command with `what`, its `fix` and its catalogue code: as one JSON document with
    --json."""
    if out.json_mode:
        error_id = failure_id(what, fix, error_code)
        out.json({"command": f"horkos {out.command}", "ok": False, "error": what, "fix": [fix],
                  "code": error_code, "error_id": error_id or None})  # fmt: skip
        raise typer.Exit(code)
    out.fail(what, fix, code, error_code=error_code)


def load(out: Console, config: Path | None) -> LoadedConfig:
    """The project's config, or the command ends with its problems and exit 3."""
    try:
        return load_config(config)
    except ConfigLoadError as error:
        show_problems(out, error)


def locate(out: Console, config: Path | None, ledger: Path | None = None) -> StateLocation:
    """The state folder `ledger` (--ledger) or the config names, by the one rule, made when it's
    the standard folder and missing. A path too long for Windows ends the command with exit 3."""
    loaded = load(out, config) if ledger is None else None
    try:
        return state_folder_for(loaded, ledger, home=Path.home())
    except PathTooLong as error:
        fail(out, error.what, error.fix, ExitCode.CONFIG, error_code=error.code)
    except OSError as error:
        what = f"Can't make the project's state folder: {error.strerror or error}."
        fix = f"check that you can write to {standard_root()}, or set paths.state in {CONFIG_NAME}."
        fail(out, what, fix, error_code="state.cant-make-folder")
