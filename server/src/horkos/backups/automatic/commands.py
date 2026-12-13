"""horkos backup auto: the one screen that answers "am I covered?", and its subcommands.

`horkos backup auto`, the same as `horkos backup auto status`, shows whether automatic backups are
on, how often, where (and whether that's another disk), how they're encrypted and kept, the last
backup, the next, and what's kept. When something's wrong, the first line says what, and its fix.
It changes nothing, so it works whether or not a server runs. Its lines are in screen.py, enable
and disable in enable.py, and run in run_command.py; cli.py registers them all.
"""

from datetime import UTC, datetime

import typer

from horkos.backups.automatic.screen import screen
from horkos.backups.automatic.status import AutoStatus, automatic_status
from horkos.output import (
    AsciiOption,
    ColorOption,
    Console,
    JsonOption,
    JsonValue,
    QuietOption,
    merge_settings,
    new_app,
    store_settings,
)
from horkos.output.commands import stored_settings
from horkos.state.locate import ConfigOption, load
from horkos.state.logged import existing_state

auto_app = new_app(
    "auto",
    "Make backups on a schedule, keep the newest, and say plainly when one fails. Off until "
    "horkos backup auto enable.",
)


@auto_app.callback(invoke_without_command=True)
def auto_command(
    ctx: typer.Context,
    config: ConfigOption = None,
    color: ColorOption = None,
    ascii_flag: AsciiOption = False,
    json_flag: JsonOption = False,
    quiet: QuietOption = False,
) -> None:
    """Show the automatic backups, as horkos backup auto status does."""
    settings = merge_settings(stored_settings(ctx), color, ascii_flag, json_flag, quiet)
    store_settings(ctx, settings)
    if ctx.invoked_subcommand is None:
        status_command(Console(settings, command="backup auto"), config)


def status_command(out: Console, config: ConfigOption = None) -> None:
    loaded = load(out, config)
    where = existing_state(loaded)
    found = automatic_status(loaded, where.folder if where else None)
    if out.json_mode:
        out.json({"command": "horkos backup auto", "ok": True, **status_data(found)})
        return
    for line in screen(found, datetime.now(UTC)):
        out.emit(line)


def status_data(found: AutoStatus) -> dict[str, JsonValue]:
    """The status as --json gives it."""
    auto, success, attempt = found.auto, found.status.last_success, found.status.last_attempt
    return {
        "enabled": auto.enabled,
        "every": auto.every,
        "at": auto.at,
        "folder": str(found.place.folder),
        "folder_exists": found.place.folder.is_dir(),
        "same_disk": found.place.same_disk,
        "encryption": found.encryption,
        "keep_last": auto.keep_last,
        "keep_days": auto.keep_days,
        "last_backup": None if success is None else {
            "time": success.time.isoformat(), "path": success.path, "events": success.events,
            "last_seq": success.last_seq, "size": success.size, "encrypted": success.encrypted,
        },
        "last_attempt": None if attempt is None else {
            "time": attempt.time.isoformat(), "outcome": attempt.outcome,
            "reason": attempt.reason, "error_id": attempt.error_id or None,
            "error_code": attempt.error_code or None,
        },
        "failures_in_a_row": found.status.failures,
        "next_due": found.next_due.isoformat() if found.next_due else None,
        "kept": [str(each.path) for each in found.kept],
        "kept_bytes": sum(each.size for each in found.kept),
        "scheduler": found.scheduler,
        "problem": found.problem or None,
    }  # fmt: skip
