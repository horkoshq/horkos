"""horkos logs: read the project's log files, filter them, follow them, and tell one error's story.

`horkos logs` prints every record in time order across the files of every process, in local time,
coloured by level. `--error <id>` finds the error a command or the room showed and prints all of it,
then what led up to it. `--json` prints records as JSON lines, one per record, for tools.
"""

import json
from contextlib import suppress
from pathlib import Path
from typing import Annotated, Any, NoReturn

import typer

from horkos.logs.events import Level
from horkos.logs.filters import BadLogsOption, Filters, make_filters
from horkos.logs.reader import Follower, Line, Tally, follow, read_all
from horkos.logs.startup import FOLDER
from horkos.logs.timeline import find_error
from horkos.logs.view import hint, show_error, show_line
from horkos.output import EVERY_DAY, Console, ExitCode, command
from horkos.state.locate import ConfigOption, LedgerOption, locate


def opt(flag: str, text: str, *more: str) -> Any:
    return typer.Option(flag, *more, help=text, show_default=False)


Some = str | None
Follow = Annotated[bool, opt("--follow", "Keep printing records as they're written.", "-f")]
LevelOpt = Annotated[Level | None, opt("--level", "Only records at this level or above.")]
Since = Annotated[Some, opt("--since", "Only records after this: 10m, 2h, 1d, or a time.")]
Until = Annotated[Some, opt("--until", "Only records before this: 10m, 2h, 1d, or a time.")]
Event = Annotated[Some, opt("--event", "Only this event, or a prefix ending in a dot: server.")]
Agent = Annotated[Some, opt("--agent", "Only records about this agent.")]
Unit = Annotated[Some, opt("--unit", "Only records about this unit.")]
Room = Annotated[Some, opt("--room", "Only records about this room.")]
Request = Annotated[Some, opt("--request", "Only records about this request id.")]
Grep = Annotated[Some, opt("--grep", "Only records with this text, in any case.")]
ErrorId = Annotated[Some, opt("--error", "Show this error in full, and what led up to it.")]
PathOnly = Annotated[bool, opt("--path", "Print the logs folder, and nothing else.")]
Utc = Annotated[bool, opt("--utc", "Show times in UTC, not local time.")]


def logs_command(
    out: Console,
    follow_flag: Follow = False,
    level: LevelOpt = None,
    since: Since = None,
    until: Until = None,
    event: Event = None,
    agent: Agent = None,
    unit: Unit = None,
    room: Room = None,
    request: Request = None,
    grep: Grep = None,
    error: ErrorId = None,
    path: PathOnly = False,
    utc: Utc = False,
    config: ConfigOption = None,
    ledger: LedgerOption = None,
) -> None:
    folder = locate(out, config, ledger).folder / FOLDER
    if path:
        if out.json_mode:
            out.json({"command": "horkos logs", "ok": True, "path": str(folder)})
        else:
            out.emit(str(folder))
        return
    if not folder.is_dir():
        fail(out, f"There are no logs for this project yet: {folder} doesn't exist.",
             "start the server with horkos serve, or check that --config or --ledger names the "
             "right project.", "logs.no-folder")  # fmt: skip
    try:
        context = {"agent": agent, "unit": unit, "room": room, "request": request}
        filters = make_filters(level=level, since=since, until=until, event=event,
                               context=context, grep=grep)  # fmt: skip
    except BadLogsOption as bad:
        fail(out, bad.what, bad.fix, bad.code, ExitCode.USAGE)
    tally = Tally()
    if error is not None:
        tell_error(out, folder, error.strip(), tally, utc=utc)
        return
    shown = list_lines(out, folder, filters, tally, utc=utc)
    if follow_flag:
        follower = Follower(folder, tally)
        follower.skip_existing()
        with suppress(KeyboardInterrupt):  # Ctrl-C ends --follow: that's no failure.
            follow(follower, lambda line: emit(out, line, filters, utc=utc))
        return
    if not out.json_mode:
        hint(out, folder, shown, tally)


def fail(
    out: Console, what: str, fix: str, code: str, exit_code: ExitCode = ExitCode.FAILED
) -> NoReturn:
    if out.json_mode:
        out.json({"command": "horkos logs", "ok": False, "error": what, "fix": [fix], "code": code})
        raise typer.Exit(exit_code)
    out.fail(what, fix, exit_code, error_code=code)


def emit(out: Console, line: Line, filters: Filters, *, utc: bool) -> bool:
    """Print `line` if it passes the filters. Returns whether it did."""
    if not filters.passes(line):
        return False
    if out.json_mode:
        out.emit(json.dumps(line, ensure_ascii=True, separators=(",", ":")))
    else:
        show_line(out, line, utc=utc)
    return True


def list_lines(
    out: Console, folder: Path, filters: Filters, tally: Tally, *, utc: bool
) -> list[Line]:
    return [line for line in read_all(folder, tally) if emit(out, line, filters, utc=utc)]


def tell_error(out: Console, folder: Path, error_id: str, tally: Tally, *, utc: bool) -> None:
    found, before, how = find_error(read_all(folder, tally), error_id)
    if found is None:
        fail(out, f"No log record has the error id {error_id} in {folder}.",
             "copy the id from the error again; a record past logging.keep_days, or over the "
             "folder's size cap, was deleted.", "logs.no-such-error")  # fmt: skip
    if out.json_mode:
        document = {"command": "horkos logs", "ok": True, "error": found, "timeline": before,
                    "timeline_holds": how}  # fmt: skip
        out.json(document)  # pyright: ignore[reportArgumentType]
        return
    show_error(out, found, before, how, utc=utc)


def register(app: typer.Typer) -> None:
    command(
        app,
        "logs",
        help="Read this project's logs: every record in time order, filtered by level, time, "
        "event, agent, unit or text; follow them; or show one error in full with --error <id>.",
        group=EVERY_DAY,
        description="Read the logs, or one error in full",
    )(logs_command)
