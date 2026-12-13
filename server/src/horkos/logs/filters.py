"""The filters of `horkos logs`: by level, time, event, context and text.

Times: --since and --until take a duration back from now, such as 30s, 10m, 2h or 1d, or an ISO
8601 time; a time with no offset is local time, as people mean it.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from horkos.logs.events import LEVELS, Level
from horkos.logs.reader import Line, context_of, when

DURATION = re.compile(r"(\d+)([smhd])")
UNITS = {"s": "seconds", "m": "minutes", "h": "hours", "d": "days"}
CONTEXT_FLAGS = {"agent": "agent", "unit": "unit", "room": "room", "request": "request_id"}


class BadLogsOption(ValueError):  # noqa: N818 (named for what happened)
    """A --since or --until value that's neither a duration nor a time."""

    code = "logs.bad-setting"

    def __init__(self, flag: str, given: str) -> None:
        self.what = f"{flag} is {given!r}, which isn't a duration or a time."
        self.fix = "give a duration such as 10m, 2h or 1d, or an ISO time such as 2026-12-13T09:30."
        super().__init__(self.what)


def parse_when(flag: str, given: str, now: datetime) -> datetime:
    """`given` as an aware time: a duration back from `now`, or an ISO time, local if naive."""
    found = DURATION.fullmatch(given.strip())
    if found:
        return now - timedelta(**{UNITS[found[2]]: int(found[1])})
    try:
        moment = datetime.fromisoformat(given.strip())
    except ValueError:
        raise BadLogsOption(flag, given) from None
    return moment if moment.tzinfo else moment.astimezone()


@dataclass(frozen=True, slots=True)
class Filters:
    """What `horkos logs` shows: every record that passes all of these."""

    level: Level = "debug"
    since: datetime | None = None
    until: datetime | None = None
    event: str | None = None
    """An event's name, such as server.listening, or a prefix ending in a dot, such as `server.`."""
    context: tuple[tuple[str, str], ...] = ()
    """Context keys and the values they must have, such as ("agent", "lead")."""
    grep: str | None = None
    """Text to find, ignoring case, anywhere in the record."""

    def passes(self, line: Line) -> bool:
        level = str(line.get("level"))
        if level in LEVELS and LEVELS.index(level) < LEVELS.index(self.level):
            return False
        if self.since is not None and when(line) < self.since:
            return False
        if self.until is not None and when(line) > self.until:
            return False
        if self.event is not None and not self._event(str(line.get("event"))):
            return False
        context = context_of(line)
        if any(context.get(key) != value for key, value in self.context):
            return False
        return self.grep is None or self.grep.casefold() in str(line).casefold()

    def _event(self, name: str) -> bool:
        assert self.event is not None  # noqa: S101 - only called with an event set.
        return name.startswith(self.event) if self.event.endswith(".") else name == self.event


def make_filters(
    *,
    level: Level | None,
    since: str | None,
    until: str | None,
    event: str | None,
    context: dict[str, str | None],
    grep: str | None,
    now: datetime | None = None,
) -> Filters:
    """The filters for the options given. Raises BadLogsOption."""
    now = now or datetime.now(UTC)
    return Filters(
        level=level or "debug",
        since=parse_when("--since", since, now) if since else None,
        until=parse_when("--until", until, now) if until else None,
        event=event,
        context=tuple((CONTEXT_FLAGS[flag], value) for flag, value in context.items() if value),
        grep=grep,
    )
