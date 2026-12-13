"""Ninety days of a laptop with a USB disk, in a few seconds: a check every hour, a backup due each
day at 03:30 in Toronto (across the spring change of clocks), events at random, one week with the
disk unplugged, one day with it full, three failures in a row, and one server killed mid-backup.

At the end: the kept set is what the rules keep, nothing else was lost (the manual, pre-restore and
other project's backups beside them included), no leftover is anywhere, and the status file
matches the folder.
"""

import random
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePath
from typing import NamedTuple

import pytest

from horkos.backups.automatic import checks, run
from horkos.backups.automatic.leftovers import leftovers
from horkos.backups.automatic.run import run_scheduled
from horkos.backups.automatic.status_file import Status, read_status, write_status
from horkos.backups.errors import BackupError
from tests.backups.automatic.kit import TORONTO, Clock, automatic, clock, job_of
from tests.backups.kit import Built, backup, build

__all__ = ["clock"]
START = datetime(2027, 1, 15, 0, 30, tzinfo=TORONTO)
DAYS, KEEP_LAST, KEEP_DAYS = 90, 7, 30
UNPLUGGED, FULL, FAILING, KILLED = range(20, 27), 40, 55, 70
OTHERS = ("acme-20270101T000000Z.horkos-backup", "pre-restore-20270101T000000Z.horkos-backup",
          "beta-auto-20270101T000000Z.horkos-backup")  # fmt: skip


class Usage(NamedTuple):
    total: int
    used: int
    free: int


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path)


def created(name: str) -> datetime:
    return datetime.strptime(name[10:26], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)


def test_ninety_days_keep_what_the_rules_keep_and_lose_nothing_else(
    built: Built, clock: Clock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    usb, away = tmp_path / "usb", tmp_path / "usb-unplugged"
    usb.mkdir()
    other = backup(built, folder=tmp_path / "manual").path.read_bytes()
    for name in OTHERS:
        (usb / name).write_bytes(other)
    job = job_of(built, usb, zone=TORONTO, every="1d", at="03:30", keep_last=KEEP_LAST,
                 keep_days=KEEP_DAYS)  # fmt: skip
    events = random.Random(8)  # noqa: S311 - which hours a test adds events in.
    failures, full, busy = [0], [False], set[int]()
    real_create, real_usage = run.create_backup, checks.shutil.disk_usage

    def create(*args: object, **kwargs: object) -> object:
        if failures[0]:
            failures[0] -= 1
            raise BackupError("The disk said no.", "check it.", code="backup.failed")
        return real_create(*args, **kwargs)  # type: ignore[arg-type]  # pyright: ignore[reportArgumentType]

    def usage(path: str) -> object:
        return Usage(10**12, 10**12, 1024) if full[0] else real_usage(path)

    monkeypatch.setattr(run, "create_backup", create)
    monkeypatch.setattr(checks.shutil, "disk_usage", usage)
    made: list[str] = []
    failed: set[str] = set()
    for hour in range(DAYS * 24):
        day, local = hour // 24, START + timedelta(hours=hour)
        if hour % 24 == 0:
            busy = set(events.sample(range(4, 24), k=events.randint(1, 3)))  # After 03:30.
            plugged = day not in UNPLUGGED
            if plugged and away.exists():
                away.rename(usb)
            elif not plugged and usb.exists():
                usb.rename(away)
            full[0] = day == FULL
            failures[0] = 3 if day == FAILING else 0
            if day == KILLED:  # A server killed mid-backup: what it leaves behind.
                (built.state / ".horkos-work-killed").mkdir()
                killed = f"acme-auto-{local:%Y%m%d}T000000Z.horkos-backup"
                (usb / f".{killed}.partial").write_bytes(b"x")
                write_status(built.state, replace(read_status(built.state) or Status(),
                                                  writing=killed))  # fmt: skip
        if hour % 24 in busy:
            built.add(events.randint(1, 20))
        clock.now = local.astimezone(UTC)
        done = run_scheduled(job, now=clock, if_due=True)
        if done.made is not None:
            made.append(done.made.path.name)
        if done.outcome == "failed":
            failed.add(done.reason)
        if day in UNPLUGGED:
            assert not usb.exists(), "the unplugged disk's folder was created"
    status = read_status(built.state)
    assert status is not None
    assert status.last_success is not None
    last = status.last_success.time
    # The rules, worked out here on their own: the newest 7, and every one younger than 30 days
    # at the last backup. Every other one this run made is gone, and only those.
    young = timedelta(days=KEEP_DAYS)
    expected = [name for index, name in enumerate(reversed(made))
                if index < KEEP_LAST or last - created(name) < young]  # fmt: skip
    assert automatic(usb) == sorted(expected)
    assert len(expected) == 30
    # Nothing else lost: the other backups are untouched, and no leftover is anywhere.
    assert all((usb / name).read_bytes() == other for name in OTHERS)
    assert leftovers(usb, built.state, "acme", status.writing) == []
    assert not [each for each in usb.iterdir() if each.name.endswith(".partial")]
    assert not list(built.state.glob(".horkos-work-*"))
    # The status file matches the folder: its last success is the newest there.
    assert PurePath(status.last_success.path).name == made[-1] == automatic(usb)[-1]
    assert status.failures == 0
    # One a day, at 03:30 in Toronto before and after the clocks went forward on March 14,
    # except while it couldn't be: the first after the disk came back is at the next check.
    days = {(created(name).astimezone(TORONTO) - START).days for name in made}
    assert set(range(DAYS)) - days == {*UNPLUGGED, FULL, FAILING}
    late = [name for name in made if f"{created(name).astimezone(TORONTO):%H:%M}" != "03:30"]
    first_checks = [START, START + timedelta(days=UNPLUGGED.stop)]  # 00:30: none yet; disk back.
    assert late == [f"acme-auto-{when.astimezone(UTC):%Y%m%dT%H%M%SZ}.horkos-backup"
                    for when in first_checks]  # fmt: skip
    assert failed == {"folder-missing", "low-disk", "failed"}
