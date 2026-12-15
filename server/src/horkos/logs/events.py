"""The event registry: every event name a log record can carry, with its level and area.

An event name answers "what kind of thing happened?" with a stable, dotted name such as
`server.listening` or `request.failed`. Event names are an API: tests assert them, `horkos logs
--event` filters on them, and none ever changes meaning. So each is declared here, once, with a
one-line description and its level, and docs/reference/log-events.md is written from this list
(horkos.errors.docs). Logging an unregistered name raises when HORKOS_LOG_STRICT is 1, as the
tests set it, and otherwise logs the record anyway with a `logs.unregistered_event` warning.

The levels, each with one meaning (LEVEL_MEANINGS): pick the level by what the reader must do.
"""

import os
import re
from dataclasses import dataclass
from typing import Literal

from horkos.logs.backup_events import AUTO_BACKUP_EVENTS
from horkos.logs.file_events import FILE_EVENTS
from horkos.logs.room_events import ROOM_EVENTS
from horkos.logs.thread_events import MESSAGE_EVENTS, THREAD_EVENTS

type Level = Literal["debug", "info", "warning", "error", "critical"]

LEVEL_MEANINGS: dict[Level, str] = {
    "debug": "Internals, useful only while debugging. Off by default.",
    "info": "Something worth knowing happened: the server started, the ledger migrated, an agent "
    "started.",
    "warning": "Horkos is degraded but working, and someone may need to act: a retry, a slow "
    "operation, a setting that weakens safety, a network file system.",
    "error": "An operation failed. The user sees a failure.",
    "critical": "Horkos can't continue and is stopping.",
}
"""What each level means. One meaning each, so a filter on a level finds what it promises."""

LEVELS: tuple[Level, ...] = tuple(LEVEL_MEANINGS)
STRICT = "HORKOS_LOG_STRICT"
"""The tool setting that makes an unregistered event raise: 1 in the tests."""
NAME_SHAPE = re.compile(r"[a-z]+(?:\.[a-z][a-z_]*)+")


@dataclass(frozen=True, slots=True)
class Event:
    """One registered event: what it means, at what level, from which area."""

    name: str
    """Stable and dotted, such as server.started: the first part is the area's short name."""
    level: Level | None
    """The level it's logged at; None when a library chooses it, as for library.logged."""
    area: str
    """The logger it's written under, such as horkos.server: what logging.levels sets."""
    description: str
    """One line: when it's written, and what its fields hold."""


EVENTS: dict[str, Event] = {}
"""Every registered event, by name, in the order registered."""


def register(name: str, level: Level | None, area: str, description: str) -> Event:
    """Declare an event. Later units add theirs at the end of this module."""
    if NAME_SHAPE.fullmatch(name) is None:
        raise ValueError(f"{name!r} isn't a dotted lowercase event name.")
    if name in EVENTS:
        raise ValueError(f"The event {name} is registered already.")
    EVENTS[name] = found = Event(name, level, area, description)
    return found


def strict() -> bool:
    """Whether an unregistered event raises: HORKOS_LOG_STRICT=1."""
    return os.environ.get(STRICT) == "1"


def r(name: str, level: Level | None, area: str, description: str) -> None:
    register(name, level, area, description)


SERVER, CLI = "horkos.server", "horkos.cli"
# fmt: off
r("server.starting", "info", SERVER, "The first record of every file: version, Python, system, "
  "config, state folder and its source, engine, listeners and log levels.")
r("server.listening", "info", SERVER, "The server listens; `on` lists each URL or socket.")
r("server.stopping", "info", SERVER, "A stop was asked for; `reason` says how. Requests in "
  "progress may finish.")
r("server.stopping_now", "warning", SERVER, "The stop was hurried: a second request, or out of "
  "time; requests in progress were cut off.")
r("server.stopped", "info", SERVER, "The server stopped in order; `duration_s` is how long it ran.")
r("server.start_failed", "error", SERVER, "The server couldn't start; the error says why.")
r("server.state_on_network", "warning", SERVER, "The state folder is on a network file system, "
  "where locks may not hold.")
r("server.record_failed", "warning", SERVER, "server.json couldn't be written; the server goes on.")
r("request.started", "debug", SERVER, "A request arrived: method, path without its query, client.")
r("request.completed", "info", "horkos.access", "A response was sent: method, path, status, "
  "duration, client. Never headers, bodies or query strings.")
r("request.failed", "error", SERVER, "A request's handler raised; the client got a 500 with the "
  "error id.")
r("ledger.migrated", "info", "horkos.ledger", "The ledger was migrated; the backup's path is kept.")
r("command.started", "info", CLI, "A command that changes state started; `command` is in context.")
r("command.failed", "error", CLI, "A command that changes state failed; the error says why.")
r("state.attached", "info", "horkos.state", "A state folder was pointed at a moved project.")
r("secret.set", "info", "horkos.secrets", "A secret was saved: name and scope, never its value.")
r("secret.unset", "info", "horkos.secrets", "A secret was removed: its name and scope.")
r("config.changed", "info", "horkos.config", "horkos.yaml was changed by a command: the keys.")
r("logs.dropped", "warning", "horkos.logs", "Records were dropped because the queue was full; "
  "`count` says how many since the last record written.")
r("logs.unregistered_event", "warning", "horkos.logs", "Code logged an event name this registry "
  "doesn't hold: a bug. The record follows.")
r("process.crashed", "critical", "horkos.process", "An exception reached the top of the process.")
r("thread.crashed", "critical", "horkos.process", "An exception ended a thread.")
r("task.crashed", "critical", "horkos.process", "An asyncio task failed and nobody awaited it.")
r("loop.problem", "warning", "horkos.process", "The event loop reported a problem with no "
  "exception, such as a slow callback.")
r("python.unraisable", "error", "horkos.process", "Python ignored an exception it couldn't raise, "
  "such as one in __del__.")
r("python.warning", "warning", "horkos.process", "Python issued a warning, such as a deprecation.")
r("library.logged", None, "aiohttp", "A library such as aiohttp logged a record of its own.")
BACKUPS = "horkos.backups"
r("backup.created", "info", BACKUPS, "A backup was made and verified: its path, project, events, "
  "last seq, files and file_bytes, if encrypted, how long. Never a key, passphrase or file name.")
r("backup.verified", "info", BACKUPS, "horkos backup verify passed every check on a backup: its "
  "path, project, event count and how long it took.")
r("restore.started", "info", BACKUPS, "A restore began, after its preview was confirmed: the "
  "backup, its project and events, and the current ledger's events.")
r("restore.completed", "info", BACKUPS, "A restore finished: the backup, its events, its files "
  "held, filled from this folder and missing, the pre-restore backup's path and how long it took.")
r("restore.rolled_back", "error", BACKUPS, "A restore failed part way and was rolled back: the "
  "backup, what was put back, and the cause.")
r("restore.recovered", "warning", BACKUPS, "A restore the machine stopped part way was rolled back "
  "when the state lock was next taken: the backup, what was put back, the pre-restore backup.")
r("restore.undone", "info", BACKUPS, "horkos restore --undo put back the state before the last "
  "restore: the pre-restore backup used, its events and files, and the new pre-restore backup.")
for name, level, text in AUTO_BACKUP_EVENTS:
    r(name, level, BACKUPS, text)
AUTH = "horkos.auth"
r("auth.token_created", "info", AUTH, "The server made its access token and wrote the token "
  "file: the file's path, never the token.")
r("auth.token_rotated", "info", AUTH, "horkos token rotate made a new access token: how many "
  "browser sessions it ended. Never a value.")
r("auth.code_issued", "info", AUTH, "horkos open was given a sign-in code: how long it works. "
  "Never the code.")
r("auth.session_started", "info", AUTH, "A browser signed in with a sign-in code: the session's "
  "label, session:<8 hex of its digest>, never its value.")
r("auth.session_ended", "info", AUTH, "A browser session ended: its label, and the reason: "
  "signed out, idle, rotated or stopped.")
r("auth.refused", "warning", AUTH, "A request without a valid credential was refused: the "
  "reason (missing, unknown, expired, in the URL, token only), method, path and client. The "
  "first per client and reason only.")
r("auth.refused_summary", "warning", AUTH, "At most once a minute, how many more requests were "
  "refused, by reason, after each client's first.")
# fmt: on
REPOS = "horkos.repos"
r(
    "repos.loaded",
    "info",
    REPOS,
    "The server read repos at start: the ids, the default, and how "
    "many problems horkos repos check finds.",
)
r(
    "repos.check_problem",
    "warning",
    REPOS,
    "At start, a repo has a problem: the repo, the check, "
    "the message and its fix. The server still starts; from P1.8 agents won't run in that repo.",
)
for name, level, text in ROOM_EVENTS:
    r(name, level, "horkos.rooms", text)
for name, level, text in THREAD_EVENTS:
    r(name, level, "horkos.threads", text)
for name, level, text in MESSAGE_EVENTS:
    r(name, level, "horkos.threads", text)
for name, level, text in FILE_EVENTS:
    r(name, level, "horkos.files", text)
