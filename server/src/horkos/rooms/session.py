"""Session: the running server a horkos rooms change talks to, through horkos.client.

With no server, or a token the server refuses, the command ends with the client's own message and
fix, exit 1. A refusal by a rule (409, 412 or 422) ends it with the server's words and fix, exit
4; anything else that fails, a missing room included, exit 1.
"""

from typing import Any
from urllib.parse import quote

from horkos.access import AccessError
from horkos.access.commands import client, room
from horkos.client import ClientError, RoomClient
from horkos.output import Console, ExitCode
from horkos.state.locate import ConfigOption, LedgerOption, fail

REFUSALS = frozenset({409, 412, 422})
"""Refused by a rule: exit 4."""


def path(reference: str, action: str = "") -> str:
    """The API path of a room, and of an action on it: /api/rooms/R-4/pause."""
    return f"/api/rooms/{quote(reference, safe='')}" + (f"/{action}" if action else "")


class Session:
    """The server this command talks to, and the config it read, when it read one."""

    def __init__(self, out: Console, config: ConfigOption, ledger: LedgerOption) -> None:
        self.out = out
        folder, self.loaded = room(out, config, ledger)
        try:
            self.talk: RoomClient = client(folder, self.loaded)
        except AccessError as error:
            fail(out, error.what, error.fix, ExitCode.FAILED, error_code=error.code)

    def send(
        self,
        method: str,
        route: str,
        body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        *,
        retry: bool = False,
    ) -> dict[str, Any]:
        """The reply's data, or the command ends with the server's refusal and its fix."""
        try:
            return self.talk.call(method, route, body, headers).data
        except ClientError as error:
            if retry and error.status == 0 and error.code == "client.cant-connect":
                return self.send(method, route, body, headers)
            code = ExitCode.REFUSED if error.status in REFUSALS else ExitCode.FAILED
            fail(self.out, error.what, error.fix, code, error_code=error.code)
        except AccessError as error:
            fail(self.out, error.what, error.fix, ExitCode.FAILED, error_code=error.code)

    def done(self, data: dict[str, Any], line: str, command: str = "", purpose: str = "") -> None:
        if self.out.json_mode:
            self.out.json({"command": f"horkos {self.out.command}", "ok": True,
                           "changed": data.get("changed", True), "room": data["room"],
                           "summary": line})  # fmt: skip
        else:
            self.out.summary(line, command, purpose)
