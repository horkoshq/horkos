"""horkos serve: start the room server on this machine.

The flags set server keys through the config loader's flag layer, so horkos config explain shows
where each value came from and the config's checks apply to them: --host takes a loopback address
only. Once listening, it prints one line, where it listens; the logs go to stderr. A config
problem, a port in use, a bad TLS file or a missing state folder prints with its fix and exits 3.
A state folder another server or command holds is refused with exit 4, naming who holds it; with
--json, the error, the fix and the holder's fields are one JSON document on stdout.
"""

from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer

from horkos.config import ConfigLoadError, load_config
from horkos.config.commands import ConfigOption, show_problems
from horkos.output import GET_STARTED, Console, command
from horkos.server.context import ServeError
from horkos.server.lifecycle import ServeOptions, run_server


class LogLevel(StrEnum):
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class LogFormatChoice(StrEnum):
    JSON = "json"
    TEXT = "text"


LedgerOption = Annotated[
    Path | None,
    typer.Option(
        "--ledger",
        help="The ledger file. Without it, ledger.db in the paths.state folder.",
        show_default=False,
    ),
]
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
LevelOption = Annotated[LogLevel, typer.Option("--log-level", help="The lowest level to log.")]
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
    log_level: LevelOption = LogLevel.INFO,
    log_format: FormatOption = None,
) -> None:
    """Start the room server, and run it until Ctrl+C or a stop signal."""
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
        log_level=log_level.value,
        log_format=log_format.value if log_format else None,
        on_ready=ready,
    )
    try:
        run_server(loaded, options)
    except ServeError as error:
        if out.json_mode:
            document = {"command": "horkos serve", "ok": False, "error": error.what}
            out.json(document | {"fix": [error.fix]} | error.data)
            raise typer.Exit(error.code) from None
        out.fail(error.what, error.fix, error.code, error.detail)


def register(app: typer.Typer) -> None:
    """Add horkos serve to the root app, under Get started on the home screen."""
    command(
        app,
        "serve",
        help="Start the room server on this machine, and run it until Ctrl+C.",
        group=GET_STARTED,
        description="Start the room server",
    )(serve_command)
