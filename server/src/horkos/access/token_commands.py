"""horkos token check, rotate and path.

check proves the CLI can reach and use the room, one step at a time: where the server listens,
that the token file is yours alone, that the server accepts the token, and how many browser
sessions are open. It's the first thing to run when something says "unauthorized". rotate makes
a new token now and signs every browser out, for when you think the token leaked. path prints
where the token file is, never what it holds, for scripts:

    curl -H "Authorization: Bearer $(cat "$(horkos token path)")" http://127.0.0.1:8787/api/auth/session
"""

from typing import Any

from horkos.access.commands import client, room, stop
from horkos.access.errors import AccessError
from horkos.access.token_file import read_token, token_path
from horkos.client import find_server
from horkos.output import Console, Item, ToneName, YesOption, ask, command, new_app
from horkos.output import tone_item as item
from horkos.state.locate import ConfigOption, LedgerOption

token_app = new_app("token", "Check, rotate or find the room's access token. None prints it.")


def row(tone: ToneName, step: str, detail: str) -> Item:
    """One step's line: what it found, shown and in --json as `detail`."""
    return item(tone, step, title=detail, step=step, detail=detail)


def check_command(out: Console, config: ConfigOption = None, ledger: LedgerOption = None) -> None:
    """Check, step by step, that the CLI can reach the room and use its access token."""
    folder, loaded = room(out, config, ledger)
    rows: list[Item] = []
    facts: dict[str, Any] = {}
    step = "server"
    try:
        located = find_server(folder)
        facts["listening"] = list(located.holder.listening)
        rows.append(row(ToneName.GO, step, f"listening on {located.address.shown}, process "
                        f"{located.holder.pid}"))  # fmt: skip
        step = "token file"
        read_token(folder)
        facts["token_file"] = str(token_path(folder))
        rows.append(row(ToneName.GO, step, f"{token_path(folder)}, readable by you alone"))
        step = "accepted"
        reply = client(folder, loaded).call("GET", "/api/auth/session")
        rows.append(row(ToneName.GO, step, "the server took the token"))
        facts["sessions"] = sessions = int(reply.data.get("sessions", 0))
        rows.append(row(ToneName.INFO, "sessions", f"{sessions} browser session"
                        f"{'' if sessions == 1 else 's'} open"))  # fmt: skip
    except AccessError as error:
        rows.append(row(ToneName.DANGER, step, error.what))
        out.items(rows)
        facts |= {"failed_step": step, "code": error.code}
        out.finish(ok=False, summary=f"The {step} step failed: {error.what}", fix=error.fix,
                   extra=facts)  # fmt: skip
        return  # pragma: no cover - finish raises.
    out.items(rows)
    out.finish(ok=True, summary="The CLI can reach the room and use its token.", extra=facts)


def rotate_command(
    out: Console, config: ConfigOption = None, ledger: LedgerOption = None, yes: YesOption = False
) -> None:
    """Make a new access token now, and sign every browser out."""
    folder, loaded = room(out, config, ledger)
    result: dict[str, Any] = {"command": "horkos token rotate"}
    try:
        talk = client(folder, loaded)
        open_now = int(talk.call("GET", "/api/auth/session").data.get("sessions", 0))
        if not yes:
            ask(out, result, f"Make a new access token and sign out {open_now} browser "
                "session(s)?", "Kept the access token.")  # fmt: skip
        talk.call("POST", "/api/auth/token/rotate")
    except AccessError as error:
        stop(out, error)
    if out.json_mode:
        out.json(result | {"ok": True, "sessions_ended": open_now})
        return
    out.summary(f"Made a new access token and signed out {open_now} browser session(s). The CLI "
                "and desktop app read the new one themselves.", "horkos open",
                "to sign a browser in again")  # fmt: skip


def path_command(out: Console, config: ConfigOption = None, ledger: LedgerOption = None) -> None:
    """Print the token file's path, never its contents."""
    folder = room(out, config, ledger)[0]
    if out.json_mode:
        out.json({"command": "horkos token path", "path": str(token_path(folder))})
    else:
        out.emit(str(token_path(folder)))


command(token_app, "check", help="Check that the CLI can reach the room and use its access "
        "token: where the server listens, that the token file is yours alone, that the server "
        "accepts it, and how many browser sessions are open.")(check_command)  # fmt: skip
ROTATE_HELP = ("Make a new access token now and sign every browser out, for when you think the "
               "token leaked. Asks first; --yes answers for scripts.")  # fmt: skip
command(token_app, "rotate", help=ROTATE_HELP)(rotate_command)
command(token_app, "path", help="Print the token file's path, never its contents, for "
        "scripts.")(path_command)  # fmt: skip
