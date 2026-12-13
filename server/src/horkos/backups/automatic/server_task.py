"""install(): run the scheduler while the server runs, and say so in the log.

create_app calls it only when backups.automatic.enabled is true. It adds a cleanup context, whose
code before `yield` starts the scheduler's task at startup and whose code after it stops the task
and waits for a running backup at cleanup, and an on_shutdown handler that cancels a running
backup as soon as the stop begins. aiohttp freezes an app's signals when it starts, so both are
added while create_app builds it. scheduler.py says why, with its sources.
"""

import asyncio
from collections.abc import AsyncGenerator

from aiohttp import web

from horkos.backups.automatic.checks import encryption_words, keys_for
from horkos.backups.automatic.job import Job
from horkos.backups.automatic.reporting import when
from horkos.backups.automatic.run import look
from horkos.backups.automatic.scheduler import Scheduler
from horkos.backups.automatic.screen import disk_words
from horkos.backups.errors import BackupError
from horkos.logs import event


def install(
    app: web.Application, job: Job, shutdown_timeout: float, **options: object
) -> Scheduler:
    """Run a Scheduler for `job` while `app` runs: a cleanup context, and an on_shutdown handler
    that cancels a running backup as soon as the stop begins. Signals freeze when the app starts,
    so both are added here, while create_app builds it."""
    scheduler = Scheduler(job, shutdown_timeout, **options)  # type: ignore[arg-type]

    async def begin(_: web.Application) -> None:
        scheduler.begin_stop()

    async def context(_: web.Application) -> AsyncGenerator[None]:
        task = asyncio.create_task(scheduler.loop(), name="horkos-automatic-backups")
        _announce(scheduler)
        yield
        await scheduler.finish_stop(task)

    app.on_shutdown.append(begin)
    app.cleanup_ctx.append(context)
    return scheduler


def _announce(scheduler: Scheduler) -> None:
    job, now = scheduler.job, scheduler.clock()
    try:
        due = max(look(scheduler.job, now)[2], now)
    except OSError:
        due = now
    disk = disk_words(job.place)
    problem = ""
    try:
        keys_for(job.auto, job.encrypt_to, job.project.id)
    except BackupError as error:
        problem = f" But: {error.what}"
    event("backup.auto_scheduled", f"Automatic backups are on: every {job.auto.every}, in "
          f"{job.place.folder} ({disk}). {encryption_words(job.auto, job.encrypt_to)} The next is "
          f"due at {when(due)}.{problem}", folder=job.place.folder, project=job.project.id,
          next_due=due, same_disk=job.place.same_disk, problem=problem.strip())  # fmt: skip
