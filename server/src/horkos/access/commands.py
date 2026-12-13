"""horkos open, and horkos token check, rotate and path: the commands that use the access token.

None prints the token, in keeping with "no command prints a secret": the file is yours to read,
and horkos token path says where it is. horkos open prints a sign-in code only inside its link,
and that link is useless after one use or 60 seconds. Every failure says which step failed and
the fix, with its catalogue code, as one JSON document with --json.
"""

from pathlib import Path
from typing import Annotated, NoReturn

import typer

from horkos.access.errors import AccessError
from horkos.access.links import PAGE, open_browser, sign_in_base
from horkos.access.sessions import CODE_SECONDS
from horkos.client import RoomClient, connect
from horkos.config import LoadedConfig
from horkos.output import EVERY_DAY, Console, ExitCode, command
from horkos.state.locate import ConfigOption, LedgerOption, fail, load, locate

PrintOption = Annotated[
    bool, typer.Option("--print", help="Print the sign-in link instead of opening a browser.")
]
UrlOption = Annotated[
    str | None,
    typer.Option(
        "--url",
        help="The address you open the room at, such as your proxy's https://room.example.org: "
        "one of the server's own names or a name in server.allowed_hosts. Without it, the "
        "server's own address.",
        show_default=False,
    ),
]
SAFE = (
    f"It works once, within {CODE_SECONDS} seconds. Open it on the machine whose browser should be "
    "signed in. It's safe to paste into your own browser, and nowhere else."
)


def stop(out: Console, error: AccessError) -> NoReturn:
    fail(out, error.what, error.fix, ExitCode.FAILED, error_code=error.code)


type Room = tuple[Path, LoadedConfig | None]


def room(out: Console, config: Path | None, ledger: Path | None) -> Room:
    """The state folder, and the config when the command reads one: not with --ledger alone."""
    folder = locate(out, config, ledger).folder
    return folder, load(out, config) if ledger is None else None


def client(folder: Path, loaded: LoadedConfig | None) -> RoomClient:
    """A client of the live server on `folder`, trusting its own TLS certificate."""
    cert = loaded.config.server.tls.cert if loaded is not None else None
    return connect(folder, Path(cert).expanduser() if cert else None)


def open_command(
    out: Console,
    config: ConfigOption = None,
    ledger: LedgerOption = None,
    print_only: PrintOption = False,
    url: UrlOption = None,
) -> None:
    """Sign a browser in to the room, with a one-time link."""
    folder, loaded = room(out, config, ledger)
    allowed = loaded.config.server.allowed_hosts if loaded is not None else ()
    try:
        talk = client(folder, loaded)
        base = sign_in_base(talk.located, url, allowed)  # Before any code is made.
        code = talk.call("POST", "/api/auth/sign-in-codes").data.get("code")
    except AccessError as error:
        stop(out, error)
    link = f"{base}{PAGE}#code={code}"
    opened = not print_only and open_browser(link)
    if out.json_mode:
        out.json({"command": "horkos open", "ok": True, "link": link, "opened": opened,
                  "expires_in": CODE_SECONDS})  # fmt: skip
    elif opened:
        out.summary("Opened the sign-in page in your browser. If it didn't appear, run horkos "
                    "open --print and open the link yourself.")  # fmt: skip
    else:
        out.emit("Open this link to sign a browser in to the room:")
        out.emit(f"  {link}")
        out.summary(SAFE)


def register(app: typer.Typer) -> None:
    """Add horkos open to the root app, and horkos token beside it."""
    from horkos.access.token_commands import token_app

    command(
        app,
        "open",
        help="Sign a browser in to the room: opens a one-time sign-in link, or prints it with "
        "--print, such as over SSH. The link works once, within 60 seconds.",
        group=EVERY_DAY,
        description="Sign a browser in to the room",
    )(open_command)
    app.add_typer(token_app, name="token")
