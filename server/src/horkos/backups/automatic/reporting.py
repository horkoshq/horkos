"""What a run logs, and how it changes the status file: a skip, a failure, a success.

A failure is logged once, as backup.auto_failed through log_error, with its error id, its cause
and what happens next; the status file keeps the id for horkos backup auto. The third failure in
a row logs backup.auto_failing, once, with the first and latest ids, and the first success after
failures logs backup.auto_recovered. No passphrase or key is ever in a record: only paths,
names and numbers.
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime

from horkos.backups.automatic.job import Job, Outcome
from horkos.backups.automatic.retention import Expired
from horkos.backups.automatic.status_file import Attempt, Status, Success
from horkos.backups.verify import Verified
from horkos.logs import event, log_error
from horkos.logs.errors import message_of

FAILING = 3
REASONS = {
    "backup.auto-folder-missing": "folder-missing",
    "backup.auto-low-disk": "low-disk",
    "backup.auto-no-passphrase": "no-passphrase",
}


def skipped(job: Job, reason: str, due: datetime) -> Outcome:
    """A run that made nothing and needs no one: not due, an unchanged room, or cancelled."""
    words = {
        "not-due": "it isn't due yet",
        "unchanged": "no event was added since the last one",
        "cancelled": "the server stopped part way, so it was cancelled",
    }[reason]
    event("backup.auto_skipped", f"No automatic backup was made: {words}. The next is due at "
          f"{when(due)}.", reason=reason, folder=job.place.folder, project=job.project.id,
          next_due=due)  # fmt: skip
    return Outcome("skipped", reason, due)


def failed(
    job: Job,
    status: Status,
    error: BaseException,
    now: datetime,
    took: float,
    due_for: Callable[[Status], datetime],
) -> tuple[Status, Outcome]:
    """A failed run: logged, counted, and kept in the status. Nothing was pruned."""
    reason = REASONS.get(str(getattr(error, "code", "")), "failed")
    failures = status.failures + 1
    attempt = Attempt(now, "failed", reason, "", str(getattr(error, "code", "")),
                      message_of(error), took)  # fmt: skip
    done = replace(status, last_attempt=attempt, failures=failures)
    due = due_for(done)
    error_id = log_error(
        error,
        event="backup.auto_failed",
        affected=f"the automatic backups in {job.place.folder}",
        action=f"made no backup and deleted nothing; it tries again at {when(due)}",
        reason=reason,
        folder=job.place.folder,
        project=job.project.id,
        failures=failures,
        next_due=due,
    )
    first = status.first_failure_id or error_id
    done = replace(done, last_attempt=replace(attempt, error_id=error_id), first_failure_id=first)
    if failures >= FAILING and not status.failing_logged:
        event("backup.auto_failing", f"The last {failures} automatic backups failed. Run horkos "
              f"logs --error {error_id} for the latest.", code="backup.auto-failing",
              failures=failures, first_error_id=first, latest_error_id=error_id,
              folder=job.place.folder, project=job.project.id)  # fmt: skip
        done = replace(done, failing_logged=True)
    return done, Outcome("failed", reason, due, error=error, error_id=error_id)


def succeeded(
    job: Job, status: Status, made: Verified, now: datetime, took: float, gone: tuple[Expired, ...]
) -> Status:
    """A made, verified and pruned run: the failures in a row end."""
    if status.failures:
        event("backup.auto_recovered", f"An automatic backup was made after {status.failures} "
              "failed in a row.", failures=status.failures, folder=job.place.folder,
              project=job.project.id)  # fmt: skip
    facts = made.manifest.ledger
    success = Success(
        made.manifest.created,
        str(made.path),
        facts.events,
        facts.last_seq,
        made.path.stat().st_size,
        made.encrypted,
    )
    return replace(
        status,
        last_attempt=Attempt(now, "made", "made", duration_s=took),
        last_success=success,
        failures=0,
        first_failure_id="",
        failing_logged=False,
        pruned=tuple(each.path.name for each in gone),
    )


def when(moment: datetime) -> str:
    """A due time in the log's words: 2026-12-14 03:30 UTC."""
    return f"{moment:%Y-%m-%d %H:%M} UTC"
