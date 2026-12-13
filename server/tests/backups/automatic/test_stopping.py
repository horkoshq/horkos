"""Stopping the server mid-backup: the backup is cancelled at its next stage and leaves no file
with a final name, the server stops within shutdown_timeout, and a backup stuck past it is
abandoned, the process exits, and the next run cleans up after it."""

import asyncio
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from aiohttp import web

from horkos.backups import create
from horkos.backups.automatic import install, run_scheduled
from horkos.backups.automatic.leftovers import leftovers
from tests.backups.automatic.kit import Clock, automatic, clock, job_of, names
from tests.backups.kit import Built, build
from tests.log_kit import Logs

__all__ = ["clock"]
SERVER = Path(__file__).parents[3]


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path)


@pytest.mark.asyncio
async def test_stopping_mid_backup_cancels_it_at_the_next_stage_within_the_timeout(
    built: Built, clock: Clock, logs: Logs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The danger: a stop that waits for a long backup, or leaves a half-made one with a name."""
    started, real = threading.Event(), create.write_archive
    job = job_of(built, named=False)
    app = web.Application()
    scheduler = install(app, job, 2.0, clock=clock, first_check=0)

    def slow(*args: object) -> None:
        started.set()
        scheduler.cancel.wait(10)  # A long archive: it ends once the stop begins.
        real(*args)  # type: ignore[arg-type]  # pyright: ignore[reportArgumentType]

    monkeypatch.setattr(create, "write_archive", slow)
    runner = web.AppRunner(app)
    await runner.setup()
    while not started.is_set():
        await asyncio.sleep(0.01)
    began = time.monotonic()
    await runner.cleanup()
    assert time.monotonic() - began < 2.0
    assert scheduler.thread is not None
    assert not scheduler.thread.is_alive()
    assert names(job.place.folder) == []
    assert not list(built.state.glob(".horkos-work-*"))
    assert logs.one("backup.auto_skipped")["fields"]["reason"] == "cancelled"  # type: ignore[index]
    assert logs.events("backup.auto_abandoned") == []


@pytest.mark.asyncio
async def test_a_backup_stuck_past_the_timeout_is_abandoned_and_logged(
    built: Built, clock: Clock, logs: Logs, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = threading.Event()
    started, real = threading.Event(), create.write_archive

    def stuck(*args: object) -> None:
        started.set()
        release.wait(10)
        real(*args)  # type: ignore[arg-type]  # pyright: ignore[reportArgumentType]

    monkeypatch.setattr(create, "write_archive", stuck)
    job = job_of(built, named=False)
    app = web.Application()
    scheduler = install(app, job, 0.3, clock=clock, first_check=0)
    runner = web.AppRunner(app)
    await runner.setup()
    while not started.is_set():
        await asyncio.sleep(0.01)
    began = time.monotonic()
    await runner.cleanup()
    assert time.monotonic() - began < 1.5
    fields = logs.one("backup.auto_abandoned")["fields"]
    assert fields["timeout_s"] == 0.3  # type: ignore[index]
    release.set()
    assert scheduler.thread is not None
    scheduler.thread.join(10)
    assert automatic(job.place.folder) == []


def test_an_abandoned_backup_lets_the_process_exit_and_the_next_run_cleans_up(
    built: Built, clock: Clock
) -> None:
    """The danger: a stuck backup keeping the server from ever exiting, or its files piling up."""
    out = built.root / "out"
    out.mkdir()
    command = [sys.executable, "-m", "tests.backups.automatic.other_process", "stuck",
               str(built.state), str(built.config), str(out)]  # fmt: skip
    began = time.monotonic()
    done = subprocess.run(command, cwd=SERVER, capture_output=True, text=True, timeout=60,  # noqa: S603
                          check=False)  # fmt: skip
    took = time.monotonic() - began
    assert done.returncode == 0, done.stderr
    stopped = done.stdout.split()
    assert stopped[:2] == ["started", "stopped"]
    assert float(stopped[2]) < 1.5
    assert stopped[3] == "True", "the backup's thread was still running at exit"
    assert took < 30
    assert automatic(out) == [], "no file with a final name"
    left = leftovers(out, built.state, "acme")
    assert left, "the abandoned backup left its partial file and work folder"
    job = job_of(built, out)
    assert run_scheduled(job, now=clock).outcome == "made"
    assert leftovers(out, built.state, "acme") == []
    assert len(automatic(out)) == 1
