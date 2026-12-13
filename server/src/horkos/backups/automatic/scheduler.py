"""The server's scheduler: a task that checks once a minute whether a backup is due, and makes it on
a thread of its own so the room keeps answering.

- It waits 2 minutes after the server starts before its first check, so a backup never slows
  start-up or the first requests. HORKOS_TEST_AUTO_BACKUP_DELAY, in seconds, shortens that wait:
  it's for tests and for trying the schedule by hand only, and is never a setting in horkos.yaml.
- Each minute it compares the wall clock with the due time (schedule.py says why it never sleeps
  until then), and when one is due, runs run_scheduled on a dedicated daemon thread. Not the
  default executor: asyncio.run waits for that at exit, up to 5 minutes, so a long backup would
  hold up the server's stop. "Daemon threads are abruptly stopped at shutdown."
- At stop: on_shutdown sets `cancelled`, which create_backup checks between its stages; the
  cleanup waits for the thread up to the time left in server.shutdown_timeout; a thread still
  running then is logged as backup.auto_abandoned, and the process exits anyway. All it leaves is
  a .partial file or a work folder, never a file with a final name, and the next run removes it.

server_task.py registers it in create_app through cleanup_ctx, only when
backups.automatic.enabled is true: aiohttp runs the code before `yield` at startup and the code
after it at cleanup ("cleanup code is called if and only if startup code was successfully
finished"), and AppRunner.cleanup fires on_shutdown, waits for running handlers, then fires
on_cleanup, which completes the cleanup contexts. Sources, checked 13 Dec 2026:
docs.aiohttp.org/en/stable/web_advanced.html, docs.python.org/3.13/library/asyncio-runner.html
and threading.html.
"""

import asyncio
import contextlib
import os
import threading
import time
from collections.abc import Awaitable, Callable
from datetime import datetime

from horkos.backups.automatic.job import Job
from horkos.backups.automatic.run import Clock, look, run_scheduled
from horkos.backups.create import utc_now
from horkos.backups.errors import BackupError
from horkos.logs import event, log_error, run_in_thread_with_context

FIRST_CHECK_S, CHECK_EVERY_S, POLL_S = 120.0, 60.0, 0.05
DELAY_VARIABLE = "HORKOS_TEST_AUTO_BACKUP_DELAY"
type Sleep = Callable[[float], Awaitable[None]]


class Scheduler:
    """The loop, the thread, and the stop, as the module docstring says."""

    def __init__(
        self,
        job: Job,
        shutdown_timeout: float,
        *,
        clock: Clock = utc_now,
        sleep: Sleep = asyncio.sleep,
        first_check: float | None = None,
    ) -> None:
        self.job, self.timeout, self.clock, self.sleep = job, shutdown_timeout, clock, sleep
        delay = os.environ.get(DELAY_VARIABLE)
        self.first_check = first_check if first_check is not None else _delay(delay)
        self.cancel = threading.Event()
        self.thread: threading.Thread | None = None
        self.stop_started = 0.0

    def due(self, now: datetime) -> bool:
        """The minute check: read without the lock; run_scheduled checks again holding it."""
        try:
            return now >= look(self.job, now)[2]
        except OSError:
            return True  # The run under the lock records what's wrong.

    async def loop(self) -> None:
        await self.sleep(self.first_check)
        while not self.cancel.is_set():
            if self.due(self.clock()):
                self.thread = run_in_thread_with_context(self.work, name="horkos-auto-backup")
                while self.thread.is_alive():
                    await asyncio.sleep(POLL_S)
            await self.sleep(CHECK_EVERY_S)

    def work(self) -> None:
        """One run, on the thread. run_scheduled records every failure itself; only a lock held
        for ten minutes reaches here."""
        try:
            run_scheduled(self.job, now=self.clock, if_due=True, cancelled=self.cancel.is_set)
        except BackupError as error:
            log_error(error, event="backup.auto_failed", affected="the automatic backups",
                      action="made no backup; it checks again in a minute", reason="busy",
                      folder=self.job.place.folder, project=self.job.project.id)  # fmt: skip

    def begin_stop(self) -> None:
        if not self.cancel.is_set():
            self.stop_started = time.monotonic()
            self.cancel.set()

    async def finish_stop(self, task: asyncio.Task[None]) -> None:
        """Stop the loop, then wait for a running backup up to what's left of the timeout."""
        self.begin_stop()
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        deadline = self.stop_started + self.timeout
        while self.thread is not None and self.thread.is_alive() and time.monotonic() < deadline:
            await asyncio.sleep(POLL_S)
        if self.thread is not None and self.thread.is_alive():
            event("backup.auto_abandoned", "The server stopped with an automatic backup still "
                  f"running after {self.timeout:g} s: it leaves no backup, and the next run "
                  "removes its files.", folder=self.job.place.folder, project=self.job.project.id,
                  timeout_s=self.timeout)  # fmt: skip


def _delay(value: str | None) -> float:
    try:
        return max(0.0, float(value)) if value else FIRST_CHECK_S
    except ValueError:
        return FIRST_CHECK_S
