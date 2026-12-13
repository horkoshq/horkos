"""horkos ledger list: the newest events first, a page at a time, or followed as they come."""

import shlex
from typing import Annotated

import typer

from horkos.ledger import MAX_PAGE, EventFilter, LedgerReader, Page
from horkos.ledger.commands.filters import (
    ActorOption,
    SinceOption,
    StreamOption,
    TypeOption,
    UntilOption,
    build_filter,
)
from horkos.ledger.commands.follow import follow
from horkos.ledger.commands.location import ConfigOption, LedgerOption, open_ledger
from horkos.ledger.commands.rows import event_data, event_items
from horkos.output import Console, ExitCode

DEFAULT_LIMIT = 50
FILTERS = ("stream", "type", "actor", "since", "until")

LimitOption = Annotated[
    int, typer.Option("--limit", min=1, max=MAX_PAGE, help="How many events to show.")
]
BeforeOption = Annotated[
    int | None,
    typer.Option(
        "--before", min=1, help="Only events before this seq: the cursor for the next page."
    ),
]
FollowOption = Annotated[
    bool,
    typer.Option(
        "--follow",
        help="Show the latest events oldest first, then each new one as it's recorded, until "
        "Ctrl-C.",
    ),
]


def next_page_command(options: dict[str, object], cursor: int) -> str:
    """The command that lists the next page with the same options."""
    words = ["horkos", "ledger", "list"]
    for name, value in options.items():
        if value is not None:
            words += [f"--{name}", shlex.quote(str(value))]
    return " ".join([*words, "--before", str(cursor)])


def show_page(out: Console, reader: LedgerReader, page: Page, options: dict[str, object]) -> None:
    if out.json_mode:
        events = [event_data(event) for event in page.events]
        out.json({"ledger": str(reader.path), "events": events, "cursor": page.cursor})
        return
    if not page.events:
        filtered = any(options[name] for name in FILTERS)
        out.summary("No events match." if filtered else "The ledger is empty.")
        return
    out.items(event_items(out, page.events))
    counted = f"{len(page.events)} event{'' if len(page.events) == 1 else 's'}, newest first."
    if page.cursor is None:
        out.summary(counted)
    else:
        out.summary(counted, next_page_command(options, page.cursor), "for the next page")


def list_command(
    out: Console,
    stream: StreamOption = None,
    type_: TypeOption = None,
    actor: ActorOption = None,
    since: SinceOption = None,
    until: UntilOption = None,
    limit: LimitOption = DEFAULT_LIMIT,
    before: BeforeOption = None,
    follow_flag: FollowOption = False,
    ledger: LedgerOption = None,
    config: ConfigOption = None,
) -> None:
    if follow_flag and before is not None:
        out.fail(
            "--follow shows the newest events, so it takes no --before.",
            "leave out --before, or --follow.",
            ExitCode.USAGE,
            error_code="ledger.bad-filter",
        )
    where: EventFilter = build_filter(out, stream, type_, actor, since, until, before)
    options: dict[str, object] = {
        "ledger": ledger,
        "config": config,
        "stream": stream,
        "type": type_,
        "actor": actor,
        "since": since,
        "until": until,
        "limit": limit if limit != DEFAULT_LIMIT else None,
    }
    with open_ledger(out, ledger, config) as reader:
        if follow_flag:
            follow(out, reader, where, limit)
            return
        show_page(out, reader, reader.page(where, limit), options)
