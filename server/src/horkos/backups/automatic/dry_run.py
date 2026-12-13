"""What a run would do now, for horkos backup auto run --dry-run, writing nothing; and the
ledger's size, which the free-space check needs."""

from datetime import datetime, timedelta

from horkos.backups.automatic.checks import needed_space
from horkos.backups.automatic.job import Job, Outcome
from horkos.backups.automatic.retention import Ours, expired


def ledger_size(job: Job) -> int:
    """The ledger's size with its -wal, or 0 when it isn't there yet: the backup says so."""
    ledger = job.sources.ledger
    sizes = (each.stat().st_size for each in (ledger, ledger.with_name(ledger.name + "-wal"))
             if each.exists())  # fmt: skip
    return sum(sizes)


def dry_run(job: Job, found: list[Ours], now: datetime, next_due: datetime) -> Outcome:
    """What a run would do now, writing nothing: pruning counts a new backup made now."""
    virtual = Ours(job.place.folder / "new", now + timedelta(seconds=1), 1, 0)
    gone = expired([*found, virtual], job.auto.keep_last, job.auto.keep_days, now)
    needed = needed_space((found[-1].size if found else None), ledger_size(job))
    reason = "due" if now >= next_due else "not-due"
    return Outcome("dry-run", reason, next_due, pruned=tuple(gone), needed=needed)
