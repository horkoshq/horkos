"""The server's scheduler: no task when automatic backups are off, a first check two minutes after
start, one check a minute against the wall clock, one backup after a long sleep, and the backup on
a thread of its own."""

import asyncio
import json
import os
from dataclasses import replace
from pathlib import Path

import pytest
from aiohttp import web

from horkos.access import Sessions
from horkos.backups.automatic import scheduler as scheduler_module
from horkos.backups.automatic import server_task as install_module
from horkos.backups.automatic.scheduler import DELAY_VARIABLE, FIRST_CHECK_S, Scheduler
from horkos.backups.automatic.server_task import install
from horkos.backups.errors import BackupError
from horkos.secrets import backends, keychain
from horkos.server import create_app
from tests.backups.automatic.kit import Clock, automatic, clock, job_of
from tests.backups.kit import Built, build
from tests.log_kit import Logs
from tests.server.kit import OPENED, ROLE, TOKEN, server_context

__all__ = ["OPENED", "clock"]


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path)


def scheduler(job_clock: Clock, built: Built, stop_after: float, every: str) -> Scheduler:
    """A scheduler whose sleeps move the fake clock, and that stops after `stop_after` seconds
    of them."""
    job = job_of(built, named=False, every=every)
    found: Scheduler

    async def sleep(seconds: float) -> None:
        job_clock.advance(seconds=seconds)
        found.slept += seconds  # type: ignore[attr-defined]
        if found.slept >= stop_after:  # type: ignore[attr-defined]
            found.cancel.set()
        await asyncio.sleep(0)

    found = Scheduler(job, 10, clock=job_clock, sleep=sleep, first_check=FIRST_CHECK_S)
    found.slept = 0.0  # type: ignore[attr-defined]
    return found


@pytest.mark.asyncio
async def test_the_first_check_waits_two_minutes_then_one_a_minute(
    built: Built, clock: Clock, logs: Logs
) -> None:
    """The danger: a backup slowing the server's start, or a check that sleeps through a day."""
    found = scheduler(clock, built, stop_after=3 * 3600, every="1h")
    await found.loop()
    # Started at 03:30:00: the first check, and the first backup, two minutes later.
    assert automatic(found.job.place.folder) == ["acme-auto-20261201T033200Z.horkos-backup"]
    skipped = logs.events("backup.auto_skipped")
    # An idle room: one unchanged skip an hour, at 04:32 and 05:32, and nothing in between.
    assert len(skipped) == 2


@pytest.mark.asyncio
async def test_a_laptop_asleep_ten_hours_makes_one_backup_on_waking(
    built: Built, clock: Clock
) -> None:
    found = scheduler(clock, built, stop_after=10 * 3600 + 200, every="1h")
    real_sleep = found.sleep

    async def asleep(seconds: float) -> None:
        if found.slept == FIRST_CHECK_S:  # type: ignore[attr-defined]
            built.add(1)
            seconds = 10 * 3600  # The lid closes for ten hours.
        await real_sleep(seconds)

    found.sleep = asleep
    await found.loop()
    assert len(automatic(found.job.place.folder)) == 2


def test_the_first_check_waits_two_minutes_unless_the_test_variable_says(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = job_of(built, named=False)
    assert Scheduler(job, 10).first_check == FIRST_CHECK_S == 120
    monkeypatch.setenv(DELAY_VARIABLE, "1.5")
    assert Scheduler(job, 10).first_check == 1.5
    monkeypatch.setenv(DELAY_VARIABLE, "soon")
    assert Scheduler(job, 10).first_check == FIRST_CHECK_S


def test_the_app_has_no_scheduler_when_automatic_backups_are_off(tmp_path: Path) -> None:
    """The danger: a scheduler nobody turned on writing backups somewhere."""
    context = server_context(tmp_path)
    assert len(create_app(replace(context, state=tmp_path), Sessions_()).cleanup_ctx) == 0
    on = tmp_path / "on"
    on.mkdir()
    data = json.loads((tmp_path / "horkos.yaml").read_text(encoding="utf-8"))
    data["backups"] = {"automatic": {"enabled": True}}
    (on / "roles").mkdir()
    (on / ROLE).write_text("You review.\n", encoding="utf-8")
    (on / "horkos.yaml").write_text(json.dumps(data), encoding="utf-8")
    from horkos.config import load_config

    loaded = load_config(on / "horkos.yaml", environ={}, cwd=on)
    enabled = replace(context, config=loaded)
    assert len(create_app(enabled, Sessions_()).cleanup_ctx) == 0, "no state folder, no task"
    assert len(create_app(replace(enabled, state=tmp_path), Sessions_()).cleanup_ctx) == 1


def Sessions_() -> Sessions:  # noqa: N802 - the kit's Sessions, made as the server makes them.
    return Sessions(TOKEN)


@pytest.mark.asyncio
async def test_install_announces_the_schedule_and_its_disk(
    built: Built, clock: Clock, logs: Logs
) -> None:
    app = web.Application()
    install(app, job_of(built, named=False), 5, clock=clock, first_check=3600)
    runner = web.AppRunner(app)
    await runner.setup()
    await runner.cleanup()
    fields = logs.one("backup.auto_scheduled")["fields"]
    assert fields["same_disk"] is True  # type: ignore[index]
    assert fields["problem"] == ""  # type: ignore[index]


def test_an_unreadable_folder_makes_the_check_run_and_the_run_record_it(
    built: Built, clock: Clock, monkeypatch: pytest.MonkeyPatch, logs: Logs
) -> None:
    def unreadable(*_: object) -> object:
        raise PermissionError("no")

    monkeypatch.setattr(scheduler_module, "look", unreadable)
    monkeypatch.setattr(install_module, "look", unreadable)
    found = Scheduler(job_of(built, named=False), 5, clock=clock)
    assert found.due(clock.now)
    install_module._announce(found)  # pyright: ignore[reportPrivateUsage]
    assert logs.one("backup.auto_scheduled")["fields"]["next_due"] == clock.now.isoformat()  # type: ignore[index]


def test_the_announcement_names_a_missing_passphrase(
    built: Built, clock: Clock, monkeypatch: pytest.MonkeyPatch, logs: Logs
) -> None:
    for name in list(os.environ):
        if name.upper().startswith("HORKOS_SECRET_"):
            monkeypatch.delenv(name)
    monkeypatch.setattr(keychain, "ALLOWED", {})
    monkeypatch.setattr(backends, "ALLOWED", {})
    monkeypatch.setattr(backends, "ADMITTED_FOR_TESTS", {})
    found = Scheduler(job_of(built, named=False, encrypt="passphrase"), 5, clock=clock)
    install_module._announce(found)  # pyright: ignore[reportPrivateUsage]
    problem = str(logs.one("backup.auto_scheduled")["fields"]["problem"])  # type: ignore[index]
    assert problem.startswith("But: ")
    assert "backup-passphrase" in problem


def test_a_lock_held_for_ten_minutes_is_logged_as_a_busy_failure(
    built: Built, clock: Clock, monkeypatch: pytest.MonkeyPatch, logs: Logs
) -> None:
    def busy(*_: object, **__: object) -> None:
        raise BackupError("Another backup held backup.lock.", "wait.", code="backup.busy")

    monkeypatch.setattr(scheduler_module, "run_scheduled", busy)
    Scheduler(job_of(built, named=False), 5, clock=clock).work()
    record = logs.one("backup.auto_failed")
    assert record["fields"]["reason"] == "busy"  # type: ignore[index]
    assert record["error"]["code"] == "backup.busy"  # type: ignore[index]
