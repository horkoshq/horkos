"""Automatic backups: turn it on once, and Horkos keeps a rolling set of verified backups of your
room, deleting only its own old ones, and tells you plainly if it ever can't.

Four guarantees, each kept by one place and proved by tests/backups/automatic:

1. Exactly as safe as a manual backup: every one is made by create_backup, with the same snapshot,
   verify before naming, encryption and exclusions. There's no second backup path (run.py).
2. Safe to leave running for months: it never fills the disk (checks.py), never deletes a backup
   it didn't make or the newest one, never deletes after a failed or skipped run or to make room
   (retention.py), and never piles up half-written files (leftovers.py).
3. Honest: every failure is logged with an error id, shown by horkos backup auto, and makes
   horkos backup auto run exit non-zero (reporting.py, status.py, commands.py).
4. Off by default, and turned on with one command that shows exactly what it changes
   (horkos backup auto enable, enable.py).

It runs two ways, through one function, run_scheduled: inside the server, by the scheduler
(scheduler.py, started by server_task.py), and from the OS scheduler with horkos backup auto run
--if-due, for machines where the server isn't always on. See docs/guides/automatic-backups.md.
"""

from horkos.backups.automatic.job import Job, Outcome, job_for
from horkos.backups.automatic.retention import prune
from horkos.backups.automatic.run import run_scheduled
from horkos.backups.automatic.schedule import next_due
from horkos.backups.automatic.scheduler import Scheduler
from horkos.backups.automatic.server_task import install
from horkos.backups.automatic.status import AutoStatus, automatic_status

__all__ = [
    "AutoStatus",
    "Job",
    "Outcome",
    "Scheduler",
    "automatic_status",
    "install",
    "job_for",
    "next_due",
    "prune",
    "run_scheduled",
]
