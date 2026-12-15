"""horkos backup auto run: one scheduled backup now, in this process, through run_scheduled.

For machines where the server isn't always on: the OS scheduler (cron, launchd or Task
Scheduler) runs `horkos backup auto run --if-due`, which does nothing until one is due. --dry-run
says what a run would do, and writes nothing. It works with automatic backups off too, and says
it ran a one-off with the configured rules. With --quiet it prints only a failure, so cron, which
mails a job's output, mails only those.

The exit code is for the scheduler, which records it (cron mails a job's output; launchd and Task
Scheduler keep its last result): 0 when a backup was made or skipped (not due, or unchanged),
since a skip isn't an error; 1 for a failure, a missing folder or a full disk included, since
those need you; 3 for a horkos.yaml with problems; 4 when another backup held backup.lock for
two minutes.
"""

from typing import Annotated

import typer

from horkos.backups.automatic.job import Outcome, job_for
from horkos.backups.automatic.run import run_scheduled
from horkos.backups.automatic.screen import due_words
from horkos.backups.create import utc_now
from horkos.backups.errors import BackupError, fail
from horkos.backups.made import NONE, files_words, held_counts, skipped_lines
from horkos.config.commands import ConfigOption
from horkos.ledger.commands.stats import file_size
from horkos.logs.errors import fix_of, message_of
from horkos.output import Console, ExitCode, JsonValue
from horkos.output.writes import stop
from horkos.state.locate import load, locate
from horkos.state.logged import logged

WAIT_SECONDS = 120.0
"""How long a run waits for another backup to finish: two minutes, then exit 4."""
COMMAND = "horkos backup auto run"
IfDueOption = Annotated[
    bool, typer.Option("--if-due", help="Do nothing unless a backup is due: for the OS scheduler.")
]
DryRunOption = Annotated[
    bool, typer.Option("--dry-run", help="Say what a run would do, and write nothing.")
]


def run_command(
    out: Console, if_due: IfDueOption = False, dry_run: DryRunOption = False,
    config: ConfigOption = None,
) -> None:  # fmt: skip
    loaded = load(out, config)
    where = locate(out, config)
    job = job_for(loaded, where.folder, where.ledger)
    quiet = out.json_mode or out.settings.quiet
    if not job.auto.enabled and not quiet:
        out.emit("Automatic backups are off: this runs one now, with the configured rules.")
    with logged(out, where if not dry_run else None, loaded):
        try:
            outcome = run_scheduled(job, if_due=if_due, dry_run=dry_run, wait=WAIT_SECONDS)
        except BackupError as error:
            fail(out, error, {"command": COMMAND})
        result: dict[str, JsonValue] = {
            "command": COMMAND, "ok": outcome.outcome != "failed", "outcome": outcome.outcome,
            "reason": outcome.reason, "next_due": outcome.due.isoformat(),
            "pruned": [str(each.path) for each in outcome.pruned],
            "path": str(outcome.made.path) if outcome.made else None,
            "enabled": job.auto.enabled,
            **(held_counts(outcome.made.manifest.held_files or NONE) if outcome.made else {}),
        }  # fmt: skip
        if outcome.outcome == "failed" and outcome.error is not None:
            what, fix = message_of(outcome.error), fix_of(outcome.error)
            code = str(getattr(outcome.error, "code", "internal.unexpected"))
            fix = fix or f"run horkos logs --error {outcome.error_id} for the cause."
            stop(out, result, what, fix,
                 ExitCode.FAILED, error_code=code, error_id=outcome.error_id)  # fmt: skip
    if out.json_mode:
        out.json(result | ({"needed_bytes": outcome.needed} if dry_run else {}))
        return
    if not out.settings.quiet:
        for line in _lines(outcome, job.place.folder, dry_run):
            out.emit(line)


def _lines(outcome: Outcome, folder: object, dry_run: bool) -> list[str]:
    due = due_words(outcome.due, utc_now())
    if dry_run:
        state = "A backup is due now." if outcome.reason == "due" else f"Not due: next {due}."
        gone = [f"  {each.path.name}, {each.age_days:g} days old: {each.rule}"
                for each in outcome.pruned]  # fmt: skip
        return [
            f"Dry run: nothing was written. {state}",
            f"Folder: {folder}. It needs {file_size(outcome.needed)} free.",
            *(["After the next backup, pruning would delete:", *gone] if gone
              else ["After the next backup, pruning would delete nothing."]),
        ]  # fmt: skip
    if outcome.outcome == "skipped":
        why = {"not-due": "it isn't due yet", "unchanged": "no event was added since the last",
               "cancelled": "it was cancelled"}[outcome.reason]  # fmt: skip
        return [f"No backup was made: {why}. The next is due {due}."]
    made = outcome.made
    assert made is not None  # noqa: S101 - a made outcome always holds its backup.
    facts, held = made.manifest.ledger, made.manifest.held_files or NONE
    lines = [f"Made {made.path}: {facts.events:,} events and {files_words(held)}, "
             f"{file_size(made.path.stat().st_size)}, verified."]  # fmt: skip
    lines += [f"Warning: {line}" for line in skipped_lines(held)]
    lines += [f"Deleted {each.path.name}: {each.rule}." for each in outcome.pruned]
    return [*lines, f"The next is due {due}."]
