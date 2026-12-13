"""StateLocked, raised when another process holds a state folder's lock, and what it says.

The words follow design/guidelines/05-terminal-and-cli.md: `error:` says what happened, one
indented line says who holds the folder and since when, and `fix:` says what to do. Each command
prints them through the output kit and exits 4, REFUSED: the folder's lock is a guard, the
guideline's "refused by a gate (... guard)", and nothing is wrong with the command, the config or
the ledger. Once the holder stops, the same command works.
"""

import socket
from datetime import datetime, timedelta
from pathlib import Path

from horkos.json_data import JsonData
from horkos.state.holder import SERVER, Holder

ELSEWHERE = "or point this one at another state folder with paths.state or --ledger."


class StateLocked(Exception):  # noqa: N818 (named for what happened)
    code = "state.locked"

    """Another process holds the lock on `folder`. `holder` is what its server.json says, or None
    when that can't be read."""

    def __init__(self, folder: Path, holder: Holder | None, now: datetime | None = None) -> None:
        words = refusal(holder, now or datetime.now().astimezone())
        super().__init__(words[0])
        self.folder, self.holder = folder, holder
        self.what, self.detail, self.fix = words

    def holder_data(self) -> JsonData:
        """The holder's fields for --json, or None."""
        return self.holder.data() if self.holder is not None else None


def refusal(holder: Holder | None, now: datetime) -> tuple[str, str, str]:
    """What happened, who holds the folder (or ""), and the fix, when `holder` has the lock. The
    start time is shown in `now`'s time zone."""
    if holder is None:
        what = "Another process has locked this state folder."
        return what, "", f"stop the Horkos server or command using it, {ELSEWHERE}"
    started = holder.started.astimezone(now.tzinfo)
    at = f"at {started:%H:%M}" if started.date() == now.date() else f"on {started:%Y-%m-%d %H:%M}"
    host = f" on {holder.host}" if holder.host != socket.gethostname() else ""
    facts = (
        f"Process {holder.pid}{host} started {at} ({ago(now - started)}), Horkos {holder.version}"
    )
    if holder.purpose != SERVER:
        what = f"The command horkos {holder.purpose} is already using this state folder."
        return what, f"{facts}.", f"wait for it to finish, {ELSEWHERE}"
    where = f"listening on {' and '.join(holder.listening)}" if holder.listening else "starting"
    fix = f"stop that server (horkos stop, or Ctrl+C in its terminal), {ELSEWHERE}"
    return "Another Horkos server is already using this state folder.", f"{facts}, {where}.", fix


def ago(elapsed: timedelta) -> str:
    """`elapsed` in words: "just now", "1 minute ago", "3 hours ago", "2 days ago"."""
    seconds = int(elapsed.total_seconds())
    for unit, size in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if (count := seconds // size) >= 1:
            return f"{count} {unit}{'' if count == 1 else 's'} ago"
    return "just now"
