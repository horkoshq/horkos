"""Another process, for the tests that need two: it holds backup.lock with a live backup's partial
file, runs a server whose automatic backup is stuck, or runs automatic backups beside the test's.

Run from the server folder: python -m tests.backups.automatic.other_process MODE STATE CONFIG OUT.
- hold: takes backup.lock, records and writes a .partial as a live automatic run does, prints
  "holding", and waits for a line on stdin, at most a minute;
- stuck: serves an app whose automatic backup never finishes, waits until the backup is inside
  write_archive, stops it with a 0.5 s timeout, prints "stopped <seconds> <thread alive>", and
  exits with the backup's thread still running;
- runs N: makes N automatic backups, adding an event before each, and records in OUT/overlap any
  moment two processes were inside create_backup at once.
Each waits at most a minute, so a test that fails never leaves one behind.
"""

import asyncio
import os
import sys
import threading
import time
from datetime import UTC
from pathlib import Path

from horkos.backups import create
from horkos.backups.automatic import install, run_scheduled
from horkos.backups.automatic.checks import Place
from horkos.backups.automatic.job import Job
from horkos.backups.automatic.status_file import Status, write_status
from horkos.backups.contents import Sources
from horkos.backups.lock import backup_lock
from horkos.backups.manifest import ProjectFacts
from horkos.config import AutomaticBackups
from horkos.ledger import LedgerStore
from tests.ledger.helpers import fill

PARTIAL = ".acme-auto-20261201T033000Z.horkos-backup.partial"


def job(state: Path, config: Path, out: Path) -> Job:
    sources = Sources(state, state / "ledger.db", config / "horkos.yaml", ("roles/a.md",))
    project = ProjectFacts(state.name, "Acme", str(config))
    auto = AutomaticBackups(enabled=True, keep_last=1000)
    return Job(sources, project, "acme", Place(out, True, True), auto, (), UTC)


def hold(state: Path, out: Path) -> None:
    with backup_lock(state):
        write_status(state, Status(writing=PARTIAL[1 : -len(".partial")]))
        (out / PARTIAL).write_bytes(b"a live backup, half written")
        print("holding", flush=True)
        sys.stdin.readline()


def stuck(found: Job) -> None:
    from aiohttp import web

    entered = threading.Event()

    def never(*args: object) -> None:
        print("started", flush=True)
        entered.set()
        time.sleep(60)

    create.write_archive = never  # type: ignore[assignment]

    async def main() -> None:
        app = web.Application()
        scheduler = install(app, found, 0.5, first_check=0)
        runner = web.AppRunner(app)
        await runner.setup()
        # Waiting on the thread being alive isn't enough: on a slow runner, the backup's work
        # before write_archive can outlast any fixed pause, and the stop then comes first.
        await asyncio.to_thread(entered.wait, 60)
        began = time.monotonic()
        await runner.cleanup()
        assert scheduler.thread is not None
        alive = scheduler.thread.is_alive()
        print(f"stopped {time.monotonic() - began:.3f} {alive}", flush=True)

    asyncio.run(main())


def runs(found: Job, count: int, out: Path) -> None:
    real = create.create_backup
    inside = out.parent / "inside"

    def watched(*args: object, **kwargs: object) -> object:
        try:
            fd = os.open(inside, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            (out.parent / "overlap").write_text("two at once", encoding="utf-8")
            raise
        try:
            time.sleep(0.05)
            return real(*args, **kwargs)  # type: ignore[arg-type]  # pyright: ignore[reportArgumentType]
        finally:
            os.close(fd)
            os.remove(inside)

    import horkos.backups.automatic.run as run

    run.create_backup = watched  # type: ignore[assignment]
    for _ in range(count):
        with LedgerStore.open(found.sources.ledger) as store:
            fill(store, 1)
        done = run_scheduled(found)
        print(done.outcome if done.outcome == "made" else done.reason, flush=True)


if __name__ == "__main__":
    mode, state, config, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
    if mode == "hold":
        hold(state, out)
    elif mode == "stuck":
        stuck(job(state, config, out))
    else:
        runs(job(state, config, out), int(sys.argv[5]), out)
