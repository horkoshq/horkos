"""run_scheduled: one backup when due and none when not, none for an idle room, one on waking from
a long sleep, leftovers removed under the lock, a dry run that writes nothing, a cancelled run
that leaves no file with a backup's name, and the status file that explains it."""

import json
import os
import stat
import sys
from pathlib import Path

import pytest

from horkos.backups.automatic.leftovers import leftovers, remove_leftovers
from horkos.backups.automatic.run import run_scheduled
from horkos.backups.automatic.status_file import Status, read_status, write_status
from horkos.backups.contents import AUTO_STATUS
from horkos.backups.disk import work_folder
from horkos.backups.verify import verify_backup
from tests.backups.automatic.kit import Clock, automatic, clock, job_of, names
from tests.backups.kit import Built, build
from tests.log_kit import Logs

__all__ = ["clock"]


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path)


def test_a_run_makes_a_verified_backup_with_the_automatic_name_and_records_it(
    built: Built, clock: Clock, logs: Logs
) -> None:
    job = job_of(built, named=False)
    outcome = run_scheduled(job, now=clock, if_due=True)
    assert (outcome.outcome, outcome.reason) == ("made", "made")
    assert automatic(job.place.folder) == ["acme-auto-20261201T033000Z.horkos-backup"]
    assert outcome.made is not None
    verify_backup(outcome.made.path, None, work_folder(built.root))
    status = read_status(built.state)
    assert status is not None
    assert status.last_success is not None
    assert (status.last_success.last_seq, status.failures) == (5, 0)
    assert status.next_due == outcome.due == clock.now + job.every
    created = logs.one("backup.created")["fields"]
    assert created["kind"] == "automatic"  # type: ignore[index]
    assert logs.one("backup.auto_started")["fields"]["last_seq"] == 5  # type: ignore[index]


def test_the_status_file_is_owner_only_and_never_in_a_backup(built: Built, clock: Clock) -> None:
    job = job_of(built, named=False)
    made = run_scheduled(job, now=clock).made
    assert made is not None
    if sys.platform != "win32":
        mode = stat.S_IMODE(os.stat(built.state / AUTO_STATUS).st_mode)
        assert mode == 0o600
    clock.advance(days=1)
    built.add(1)
    second = run_scheduled(job, now=clock).made
    assert second is not None
    from tests.backups.kit import members

    assert all(AUTO_STATUS not in info.name for info, _ in members(second.path))


def test_an_idle_room_makes_no_new_backup_and_one_event_makes_one_at_the_next_due_time(
    built: Built, clock: Clock, logs: Logs
) -> None:
    """The danger: identical backups piling up while nothing happens, pushing the useful ones
    out."""
    job = job_of(built, named=False, every="1d")
    run_scheduled(job, now=clock, if_due=True)
    for _ in range(3):
        clock.advance(days=1)
        assert run_scheduled(job, now=clock, if_due=True).reason == "unchanged"
    assert len(automatic(job.place.folder)) == 1
    built.add(1)
    clock.advance(hours=12)
    assert run_scheduled(job, now=clock, if_due=True).reason == "not-due"
    clock.advance(hours=12)
    assert run_scheduled(job, now=clock, if_due=True).outcome == "made"
    assert len(automatic(job.place.folder)) == 2
    assert [r["fields"]["reason"] for r in logs.events("backup.auto_skipped")][:3] == [  # type: ignore[index]
        "unchanged"] * 3  # fmt: skip


def test_a_laptop_asleep_over_the_due_time_makes_exactly_one_backup_on_waking(
    built: Built, clock: Clock
) -> None:
    """The danger: a sleep making one backup per missed interval on waking, or none at all."""
    job = job_of(built, named=False, every="1h")
    run_scheduled(job, now=clock, if_due=True)
    built.add(1)
    clock.advance(hours=10)  # Asleep: ten due times missed.
    made = [run_scheduled(job, now=clock, if_due=True).outcome for _ in range(5)]
    assert made == ["made", "skipped", "skipped", "skipped", "skipped"]
    assert len(automatic(job.place.folder)) == 2


def test_leftovers_are_removed_under_the_lock_and_only_this_projects(
    built: Built, clock: Clock, logs: Logs
) -> None:
    """The danger: half-written files piling up after kills, or someone else's being removed:
    another project's, or a same-named project's live one in a shared folder."""
    job = job_of(built, named=False)
    folder, home = job.place.folder, built.state / "backups"
    home.mkdir(exist_ok=True)
    stamp = "20261130T033000Z.horkos-backup"
    recorded = f"acme-auto-{stamp}"
    ours = [folder / f".{recorded}.partial", home / f".acme-auto-{stamp}.age.partial",
            home / f".acme-{stamp}.partial", home / f".pre-restore-{stamp}.partial"]  # fmt: skip
    theirs = [folder / ".acme-auto-20261130T040000Z.horkos-backup.partial",  # Same name, live.
              folder / f".acme-{stamp}.partial", folder / f".beta-auto-{stamp}.partial",
              folder / ".acme-auto-x.horkos-backup.partial", folder / "keep.partial"]  # fmt: skip
    for each in ours + theirs:
        each.write_bytes(b"half")
    work = built.state / ".horkos-work-abc123"
    (work / "inner").mkdir(parents=True)
    write_status(built.state, Status(writing=recorded))  # A run killed while writing it.
    with pytest.raises(RuntimeError, match=r"backup\.lock"):
        remove_leftovers(folder, built.state, "acme", built.project.id)
    run_scheduled(job, now=clock)
    assert not any(each.exists() for each in ours)
    assert all(each.exists() for each in theirs)
    assert not work.exists()
    assert leftovers(folder, built.state, "acme", recorded) == []
    assert logs.one("backup.leftovers_removed")["fields"]["count"] == 5  # type: ignore[index]
    status = read_status(built.state)
    assert status is not None
    assert status.writing == ""


def test_a_dry_run_writes_nothing_and_says_what_pruning_would_delete(
    built: Built, clock: Clock
) -> None:
    job = job_of(built, named=False, every="1h", keep_last=2)
    for _ in range(2):
        run_scheduled(job, now=clock)
        built.add(1)
        clock.advance(hours=1)
    before = names(job.place.folder), sorted(os.listdir(built.state))
    status = (built.state / AUTO_STATUS).read_bytes()
    (job.place.folder / ".acme-auto-20261130T033000Z.horkos-backup.partial").write_bytes(b"x")
    outcome = run_scheduled(job, now=clock, dry_run=True)
    assert (outcome.outcome, outcome.reason) == ("dry-run", "due")
    assert [each.path.name for each in outcome.pruned] == [automatic(job.place.folder)[0]]
    assert outcome.needed > 100 * 1024**2
    after = names(job.place.folder), sorted(os.listdir(built.state))
    partial = ".acme-auto-20261130T033000Z.horkos-backup.partial"
    assert (sorted([*before[0], partial]), before[1]) == after
    assert (built.state / AUTO_STATUS).read_bytes() == status


def test_a_cancelled_run_leaves_no_file_with_a_backups_name_and_is_not_a_failure(
    built: Built, clock: Clock, logs: Logs
) -> None:
    job = job_of(built, named=False)
    outcome = run_scheduled(job, now=clock, cancelled=lambda: True)
    assert (outcome.outcome, outcome.reason) == ("skipped", "cancelled")
    assert names(job.place.folder) == []
    assert not list(built.state.glob(".horkos-work-*"))
    status = read_status(built.state)
    assert status is not None
    assert status.failures == 0
    assert run_scheduled(job, now=clock, if_due=True).outcome == "made"
    assert logs.events("backup.auto_failed") == []


def test_a_damaged_status_file_is_rebuilt_from_the_folder(built: Built, clock: Clock) -> None:
    """The danger: a torn or edited status file stopping backups, or making them forget the
    last one and start again at once."""
    job = job_of(built, named=False, every="1d")
    run_scheduled(job, now=clock)
    for damage in ("{", '{"format": 1}', json.dumps({"format": 2}), '{"format": 1, "last_'
                   'attempt": null, "last_success": null, "next_due": null, "failures": "x", '
                   '"first_failure_id": "", "failing_logged": false, "pruned": []}'):  # fmt: skip
        (built.state / AUTO_STATUS).write_text(damage, encoding="utf-8")
        assert read_status(built.state) is None
        clock.advance(hours=1)
        assert run_scheduled(job, now=clock).reason == "unchanged"
    clock.advance(days=1)
    (built.state / AUTO_STATUS).unlink()
    built.add(1)
    assert run_scheduled(job, now=clock, if_due=True).outcome == "made"


def test_the_status_file_takes_only_what_it_can_write() -> None:
    with pytest.raises(TypeError, match="can't be written to the status file"):
        Status(pruned=(object(),)).to_json()  # type: ignore[arg-type]  # pyright: ignore[reportArgumentType]
