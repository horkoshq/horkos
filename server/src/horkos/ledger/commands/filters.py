"""The filter options that list and export share, and the times people type and read.

People type times in their local time, or with an offset; the ledger keeps UTC. Lists show
local time, exports and --json show UTC.
"""

from datetime import UTC, datetime, timedelta
from typing import Annotated

import typer

from horkos.ledger import EventFilter, LedgerError
from horkos.output import Console, ExitCode

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
TIME_FIX = (
    "give a date or a time, such as 2026-12-12 or 2026-12-12T09:30, in your local time, or "
    "with an offset such as +01:00 or Z."
)

StreamOption = Annotated[
    str | None, typer.Option("--stream", help="Only events about this, such as room:R-1.")
]
TypeOption = Annotated[
    str | None,
    typer.Option(
        "--type",
        help="Only events of this type, such as ask.created, or of every type that "
        "starts with a prefix ending in a dot, such as ask.",
    ),
]
ActorOption = Annotated[
    str | None, typer.Option("--actor", help="Only events by this actor, such as dana.")
]
SinceOption = Annotated[
    str | None,
    typer.Option("--since", help="Only events at or after this date or time, such as 2026-12-01."),
]
UntilOption = Annotated[
    str | None, typer.Option("--until", help="Only events before this date or time.")
]


def parse_time(out: Console, option: str, text: str) -> int:
    """A date or time someone typed, in microseconds since the epoch. Local unless it says."""
    try:
        moment = datetime.fromisoformat(text).astimezone(UTC)
    except (ValueError, OverflowError):
        out.fail(
            f"{option} {text} isn't a date or a time.",
            TIME_FIX,
            ExitCode.USAGE,
            error_code="ledger.bad-filter",
        )
    return (moment - EPOCH) // timedelta(microseconds=1)


def local_time(micros: int) -> str:
    """A time from the ledger in this machine's local time, to the second."""
    moment = EPOCH + timedelta(microseconds=micros)
    return moment.astimezone().strftime("%Y-%m-%d %H:%M:%S")


def build_filter(
    out: Console,
    stream: str | None = None,
    type_: str | None = None,
    actor: str | None = None,
    since: str | None = None,
    until: str | None = None,
    before: int | None = None,
) -> EventFilter:
    """The filter the options ask for, or a usage error that says what's wrong."""
    try:
        return EventFilter(
            stream=stream,
            type=type_,
            actor=actor,
            since=parse_time(out, "--since", since) if since is not None else None,
            until=parse_time(out, "--until", until) if until is not None else None,
            before_seq=before,
        )
    except LedgerError as error:
        out.fail(
            error.what,
            error.fix or "check the filter options.",
            ExitCode.USAGE,
            error_code=error.code,
        )
