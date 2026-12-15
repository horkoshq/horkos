"""Failures: retried at 15 minutes, then an hour, then the schedule; three in a row logged once as
auto_failing; a success logs auto_recovered; nothing pruned after a failed or skipped run; a
missing folder never created; and low disk skips without deleting anything to make room."""

from datetime import timedelta
from pathlib import Path
from typing import NamedTuple, cast

import pytest

from horkos.backups.automatic import checks, run
from horkos.backups.automatic.checks import MARGIN, needed_space, same_disk
from horkos.backups.automatic.dry_run import dry_run
from horkos.backups.automatic.job import Outcome
from horkos.backups.automatic.run import run_scheduled
from horkos.backups.automatic.status_file import read_status
from horkos.backups.errors import BackupError
from tests.backups.automatic.kit import Clock, automatic, clock, job_of
from tests.backups.kit import Built, add_files, build
from tests.log_kit import Logs, Record

__all__ = ["clock"]


class Usage(NamedTuple):
    total: int
    used: int
    free: int


def fields_of(record: Record, key: str = "fields") -> dict[str, object]:
    return cast(dict[str, object], record[key])


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path)


def breaking(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    """Make create_backup fail while the list's last item is True."""
    switch = [True]
    real = run.create_backup

    def create(*args: object, **kwargs: object) -> object:
        if switch[-1]:
            raise BackupError("The disk said no.", "free some space.", code="backup.failed")
        return real(*args, **kwargs)  # type: ignore[arg-type]  # pyright: ignore[reportArgumentType]

    monkeypatch.setattr(run, "create_backup", create)
    return switch


def test_a_failure_is_retried_at_15_minutes_then_an_hour_and_logged_failing_once(
    built: Built, clock: Clock, logs: Logs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The danger: a failure that goes unnoticed, or that retries every minute for a week."""
    job = job_of(built, named=False, every="1d", keep_last=1)
    run_scheduled(job, now=clock)
    built.add(1)
    clock.advance(days=1)
    switch = breaking(monkeypatch)
    first = run_scheduled(job, now=clock, if_due=True)
    assert (first.outcome, first.due - clock.now) == ("failed", timedelta(minutes=15))
    clock.advance(minutes=14)
    assert run_scheduled(job, now=clock, if_due=True).reason == "not-due"
    clock.advance(minutes=1)
    second = run_scheduled(job, now=clock, if_due=True)
    assert second.due - clock.now == timedelta(hours=1)
    clock.advance(hours=1)
    third = run_scheduled(job, now=clock, if_due=True)
    assert third.due - clock.now == timedelta(days=1)
    clock.advance(days=1)
    fourth = run_scheduled(job, now=clock, if_due=True)
    failing = fields_of(logs.one("backup.auto_failing"))
    expected = {"failures": 3, "first_error_id": first.error_id, "latest_error_id": third.error_id}
    assert failing | expected == failing
    ids = [first.error_id, second.error_id, third.error_id, fourth.error_id]
    found = [fields_of(record, "error")["id"] for record in logs.events("backup.auto_failed")]
    assert found == ids
    assert len(automatic(job.place.folder)) == 1, "nothing pruned after a failure"
    status = read_status(built.state)
    assert status is not None
    assert status.failures == 4
    switch.append(False)
    clock.advance(days=1)
    assert run_scheduled(job, now=clock, if_due=True).outcome == "made"
    assert fields_of(logs.one("backup.auto_recovered"))["failures"] == 4
    status = read_status(built.state)
    assert status is not None
    assert (status.failures, status.failing_logged) == (0, False)
    assert len(automatic(job.place.folder)) == 1


def test_nothing_is_pruned_after_a_skipped_run(built: Built, clock: Clock) -> None:
    job = job_of(built, named=False, every="1h", keep_last=1, keep_days=None)
    run_scheduled(job, now=clock)
    old = automatic(job.place.folder)
    clock.advance(days=30)
    assert run_scheduled(job, now=clock).reason == "unchanged"
    assert automatic(job.place.folder) == old


def test_a_missing_configured_folder_is_never_created_and_is_looked_for_every_15_minutes(
    built: Built, clock: Clock, tmp_path: Path, logs: Logs
) -> None:
    """The danger: an unplugged USB disk's empty mount point filled with backups on the system
    disk the user thinks are on the other one."""
    missing = tmp_path / "usb" / "horkos"
    job = job_of(built, missing, every="1d")
    outcomes: list[Outcome] = []
    for _ in range(4):
        outcomes.append(run_scheduled(job, now=clock, if_due=True))
        clock.advance(minutes=15)
    assert [each.reason for each in outcomes] == ["folder-missing"] * 4
    assert not missing.exists()
    assert not missing.parent.exists()
    assert outcomes[1].due - outcomes[0].due == timedelta(minutes=15)
    record = logs.events("backup.auto_failed")[0]
    assert fields_of(record, "error")["code"] == "backup.auto-folder-missing"
    assert record["message"] == (
        f"The backup folder {missing} isn't there. Is the disk plugged in and mounted? Horkos "
        "will try again in 15 minutes."
    )
    missing.mkdir(parents=True)
    assert run_scheduled(job, now=clock, if_due=True).outcome == "made"


def test_low_disk_skips_and_deletes_nothing_to_make_room(
    built: Built, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The danger: deleting old backups to fit a new one, losing the last good copy."""
    job = job_of(built, named=False, every="1h", keep_last=1)
    run_scheduled(job, now=clock)
    kept = automatic(job.place.folder)
    built.add(1)
    clock.advance(hours=1)

    def full(path: object) -> Usage:
        return Usage(10**9, 10**9, 1024)

    monkeypatch.setattr(checks.shutil, "disk_usage", full)
    outcome = run_scheduled(job, now=clock, if_due=True)
    assert (outcome.outcome, outcome.reason) == ("failed", "low-disk")
    assert "has 0 MiB free, and an automatic backup needs 100 MiB" in str(outcome.error)
    assert automatic(job.place.folder) == kept


def test_the_space_needed_is_twice_the_last_backup_or_the_ledger_plus_100_mib() -> None:
    assert needed_space(10, 999) == 20 + 100 * 1024**2
    assert needed_space(None, 999) == 1998 + 100 * 1024**2


def test_the_first_backups_space_check_counts_the_stored_files(built: Built, clock: Clock) -> None:
    """The danger: a first backup that fills the disk midway, since it holds every recorded file
    and only the ledger was counted."""
    add_files(built, b"x" * 300_000)
    job = job_of(built, named=False)
    ledger = sum(
        p.stat().st_size for p in built.state.glob("ledger.db*") if not p.name.endswith("shm")
    )
    needed = dry_run(job, [], clock(), clock()).needed
    assert needed == 2 * (ledger + 300_000) + MARGIN


def test_the_same_disk_is_told_apart_from_another(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The danger: backups on the ledger's own disk that the user thinks would survive it."""
    assert same_disk(tmp_path / "missing" / "deeper", tmp_path)
    real = checks.device

    def device(path: Path | str) -> int:
        return real(path) + str(path).endswith("other")

    (tmp_path / "other").mkdir()
    monkeypatch.setattr(checks, "device", device)
    assert not same_disk(tmp_path / "other", tmp_path)
    assert not same_disk(tmp_path, tmp_path / "gone-state")
