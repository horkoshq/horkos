"""run_scheduled: one automatic backup, the one path the server's scheduler and `horkos backup auto
run` both take, in this order:

1. take backup.lock, so the server and a cron job never run two at once, and the status file
   has one writer at a time;
2. remove leftovers a killed backup left (leftovers.py: safe only because the lock is held);
3. check the folder, skip an unchanged room, check the disk and the keys (checks.py);
4. make the backup with create_backup, the same one horkos backup makes;
5. prune, only after that backup was made and verified (retention.py);
6. write the status file (status_file.py).

Every failure is logged once as backup.auto_failed, with its error id, and kept in the status file
for horkos backup auto (reporting.py). Later units surface it further: a needs-you item in the
web app (P4.3-1) and a webhook (P5.13-1).
"""

import time
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from horkos.backups.archive import automatic_prefix, name_for
from horkos.backups.automatic.checks import check_folder, check_space, keys_for, needed_space
from horkos.backups.automatic.dry_run import dry_run as _dry_run
from horkos.backups.automatic.dry_run import ledger_size
from horkos.backups.automatic.job import Job, Outcome
from horkos.backups.automatic.leftovers import remove_leftovers
from horkos.backups.automatic.rebuild import rebuilt
from horkos.backups.automatic.reporting import failed, skipped, succeeded
from horkos.backups.automatic.retention import Ours, ours, prune
from horkos.backups.automatic.schedule import due_time
from horkos.backups.automatic.status_file import Attempt, Status, read_status, write_status
from horkos.backups.create import Target, create_backup, utc_now
from horkos.backups.errors import BackupCancelled
from horkos.backups.lock import WAIT_SECONDS, backup_lock
from horkos.ledger import LedgerReader
from horkos.logs import event

type Clock = Callable[[], datetime]


def look(job: Job, now: datetime) -> tuple[Status, list[Ours], datetime]:
    """The status, this project's automatic backups oldest first, and when the next is due. Read
    without the lock by the scheduler's minute check; run_scheduled reads it again holding it."""
    status = read_status(job.sources.state)
    found = ours(job.place.folder, job.slug, job.project.id, _owned(status))
    if status is None:
        newest = found[-1] if found else None
        status = rebuilt(newest.path if newest else None, newest.created if newest else None)
    return status, found, due(job, status, found, now)


def _owned(status: Status | None) -> frozenset[str]:
    """The encrypted backups this project made: retention.py says why it needs a record."""
    return frozenset(status.encrypted_made) if status else frozenset()


def due(job: Job, status: Status, found: list[Ours], now: datetime) -> datetime:
    newest = found[-1].created if found else None
    attempt, failures = status.last_attempt, status.failures
    return due_time(newest, job.every, job.at, job.zone, now, attempt, failures)


def run_scheduled(
    job: Job,
    *,
    now: Clock = utc_now,
    if_due: bool = False,
    dry_run: bool = False,
    cancelled: Callable[[], bool] | None = None,
    wait: float = WAIT_SECONDS,
) -> Outcome:
    """Run one automatic backup as the module docstring says. Raises BackupError backup.busy when
    another backup holds the lock past `wait` seconds; every other failure is an Outcome."""
    state, folder, project = job.sources.state, job.place.folder, job.project.id
    with backup_lock(state, wait):
        started, clock = time.monotonic(), now()
        status, found, next_due = look(job, clock)
        if if_due and clock < next_due:
            return skipped(job, "not-due", next_due)
        if dry_run:
            return _dry_run(job, found, clock, next_due)
        remove_leftovers(folder, state, job.slug, project, status.writing)
        try:
            check_folder(job.place)
            last_seq = _last_seq(job.sources.ledger)
            if _unchanged(status, found, last_seq):
                done = replace(status, last_attempt=Attempt(clock, "skipped", "unchanged"))
                return _finish(job, done, skipped(job, "unchanged", due(job, done, found, clock)))
            check_space(folder, needed_space(_last_size(found), ledger_size(job)))
            keys = keys_for(job.auto, job.encrypt_to, project)
            event("backup.auto_started", f"Making an automatic backup in {folder}.",
                  folder=folder, project=project, last_seq=last_seq)  # fmt: skip
            name = name_for(folder, automatic_prefix(job.slug), now(), keys is not None)
            write_status(state, status := replace(status, writing=name))  # Before a byte of it.
            made = create_backup(job.sources, job.project, Target(folder, name), keys, cancelled)
        except BackupCancelled:
            done = replace(status, last_attempt=Attempt(clock, "skipped", "cancelled"))
            return _finish(job, done, skipped(job, "cancelled", due(job, done, found, clock)))
        except Exception as error:
            took = round(time.monotonic() - started, 3)
            done, outcome = failed(job, status, error, clock, took,
                                   lambda each: due(job, each, found, clock))  # fmt: skip
            return _finish(job, done, outcome)
        owned = _owned(status) | frozenset([made.path.name] if made.encrypted else [])
        rules = (job.auto.keep_last, job.auto.keep_days)
        gone = tuple(prune(folder, job.slug, project, *rules, clock, owned=owned))
        took = round(time.monotonic() - started, 3)
        kept = ours(folder, job.slug, project, owned)
        sealed = tuple(each.path.name for each in kept if each.path.suffix == ".age")
        done = replace(succeeded(job, status, made, clock, took, gone), encrypted_made=sealed)
        after = due(job, done, kept, clock)
        return _finish(job, done, Outcome("made", "made", after, made=made, pruned=gone))


def _finish(job: Job, status: Status, outcome: Outcome) -> Outcome:
    write_status(job.sources.state, replace(status, next_due=outcome.due, writing=""))
    return outcome


def _unchanged(status: Status, found: list[Ours], last_seq: int) -> bool:
    """Whether the newest automatic backup is the last success, and holds the ledger's last seq."""
    success = status.last_success
    if success is None or not found or success.last_seq is None:
        return False
    return Path(success.path).name == found[-1].path.name and success.last_seq == last_seq


def _last_seq(ledger: Path) -> int:
    with LedgerReader.open(ledger) as reader:
        return reader.last_seq()


def _last_size(found: list[Ours]) -> int | None:
    return found[-1].size if found else None
