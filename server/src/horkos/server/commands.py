"""horkos serve: start the room server on this machine.

The flags set server keys through the config loader's flag layer, so horkos config explain shows
where each value came from and the config's checks apply to them: --host takes a loopback address
only. Once listening, it prints one line, where it listens; the logs go to stderr. A config
problem, a port in use, a bad TLS file or a state path too long for Windows prints with its fix
and exits 3. With no --ledger and no paths.state, the ledger is in the project's standard state
folder (horkos.state), made the first time.
A state folder another server or command holds is refused with exit 4, naming who holds it; with
--json, the error, the fix and the holder's fields are one JSON document on stdout.
"""

from enum import StrEnum
from typing import Annotated

import typer

from horkos.config import ConfigLoadError, load_config
from horkos.config.commands import ConfigOption, show_problems
from horkos.logs import BadLogLevel
from horkos.output import GET_STARTED, Console, ExitCode, command
from horkos.server.context import ServeError
from horkos.server.lifecycle import ServeOptions, run_server
from horkos.state.locate import LedgerOption


class LogLevel(StrEnum):
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class LogFormatChoice(StrEnum):
    JSON = "json"
    TEXT = "text"


HostOption = Annotated[
    str | None,
    typer.Option(
        "--host", help="Sets server.host: 127.0.0.1, ::1 or localhost.", show_default=False
    ),
]
PortOption = Annotated[
    int | None,
    typer.Option("--port", help="Sets server.port. 0 picks a free port.", show_default=False),
]
SocketOption = Annotated[
    str | None,
    typer.Option(
        "--socket",
        help="Sets server.socket: a Unix socket for your proxy, on Linux and macOS.",
        show_default=False,
    ),
]
LevelOption = Annotated[
    LogLevel | None,
    typer.Option(
        "--log-level",
        help="The lowest level to log, to the files and the screen both. Without it, "
        "HORKOS_LOG_LEVEL, then logging.level and logging.console_level, then info.",
        show_default=False,
    ),
]
FormatOption = Annotated[
    LogFormatChoice | None,
    typer.Option(
        "--log-format",
        help="json or text. Without it, text on a terminal and JSON otherwise.",
        show_default=False,
    ),
]


def serve_command(
    out: Console,
    config: ConfigOption = None,
    ledger: LedgerOption = None,
    host: HostOption = None,
    port: PortOption = None,
    socket: SocketOption = None,
    log_level: LevelOption = None,
    log_format: FormatOption = None,
) -> None:
    """Start the room server, and run it until Ctrl+C, horkos stop or another stop request."""
    given = {"--host": host, "--port": port, "--socket": socket}
    keys = {"--host": "server.host", "--port": "server.port", "--socket": "server.socket"}
    flags = {keys[flag]: (value, flag) for flag, value in given.items() if value is not None}
    try:
        loaded = load_config(config, flags=flags)
    except ConfigLoadError as error:
        show_problems(out, error)

    def ready(where: tuple[str, ...]) -> None:
        if out.json_mode:
            out.json({"command": "horkos serve", "listening": list(where)})
        else:
            out.summary(f"Horkos is listening on {' and '.join(where)}")

    options = ServeOptions(
        ledger=ledger,
        log_level=log_level.value if log_level else None,
        log_format=log_format.value if log_format else None,
        on_ready=ready,
    )
    try:
        run_server(loaded, options)
    except (ServeError, BadLogLevel) as error:
        exit_code = error.exit_code if isinstance(error, ServeError) else ExitCode.USAGE
        error_id = error.error_id if isinstance(error, ServeError) else ""
        if out.json_mode:
            document = {"command": "horkos serve", "ok": False, "error": error.what}
            document |= {"fix": [error.fix], "code": error.code, "error_id": error_id or None}
            out.json(document | (error.data if isinstance(error, ServeError) else {}))
            raise typer.Exit(exit_code) from None
        detail = error.detail if isinstance(error, ServeError) else ()
        out.fail(error.what, error.fix, exit_code, detail, error_code=error.code, error_id=error_id)


def register(app: typer.Typer) -> None:
    """Add horkos serve to the root app, under Get started on the home screen."""
    command(
        app,
        "serve",
        help="Start the room server on this machine, and run it until Ctrl+C or horkos stop.",
        group=GET_STARTED,
        description="Start the room server",
    )(serve_command)
