"""restore.py: prepare, confirm and run in that order, each end logged, the decrypted copy removed
however it ends, and --undo finding the newest pre-restore backup by its time and then its -N."""

from pathlib import Path

import pytest

from horkos.backups.errors import BackupError
from horkos.backups.prepare import Prepared
from horkos.backups.restore import newest_pre_restore, restore, undo_restore
from tests.backups.kit import Built, backup, build, events, state_bytes
from tests.log_kit import Logs


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path, events=5)


@pytest.fixture
def older(built: Built) -> Path:
    made = backup(built).path
    built.add(3)
    return made


def test_a_restore_logs_its_start_and_its_end(built: Built, older: Path, logs: Logs) -> None:
    seen: list[Prepared] = []
    done = restore(built.request(older), seen.append)
    assert seen == [done.prepared]
    assert not done.prepared.work.exists()
    started = logs.one("restore.started")
    assert started["message"] == f"Restoring {older}."
    assert started["fields"] == {"backup": str(older), "project": "acme-0a1b2c", "events": 5,
                                 "current_events": 8}  # fmt: skip
    completed = logs.one("restore.completed")
    fields = completed["fields"]
    assert isinstance(fields, dict)
    assert completed["message"] == (
        f"Restored {older}: 5 events; the pre-restore backup is {done.pre_restore}."
    )
    assert fields["pre_restore"] == str(done.pre_restore)
    assert fields["events"] == 5
    assert isinstance(fields["duration_s"], float)
    assert logs.events("restore.undone") == []


def test_a_restore_into_an_empty_folder_counts_no_current_events(
    built: Built, older: Path, logs: Logs
) -> None:
    built.ledger.unlink()
    done = restore(built.request(older), lambda _: None)
    assert done.pre_restore is None
    assert logs.one("restore.started")["fields"]["current_events"] == 0  # pyright: ignore[reportIndexIssue]
    assert str(logs.one("restore.completed")["message"]).endswith(
        "the pre-restore backup is not needed."
    )


def test_a_declined_confirmation_changes_nothing_and_removes_the_work(
    built: Built, older: Path, logs: Logs
) -> None:
    before = state_bytes(built.state)
    asked: list[Path] = []

    def declined(prepared: Prepared) -> None:
        asked.append(prepared.work)
        raise BackupError("Declined.", "nothing to do.", code="backup.failed")

    with pytest.raises(BackupError, match="Declined"):
        restore(built.request(older), declined)
    assert state_bytes(built.state) == before
    assert asked
    assert not asked[0].exists()
    assert not list(built.state.glob(".horkos-work-*"))
    assert not list((built.state / "backups").glob("pre-restore-*"))
    assert logs.events("restore.started") == []


def test_undo_restores_the_newest_pre_restore_backup_and_logs_it(
    built: Built, older: Path, logs: Logs
) -> None:
    current = events(built.ledger)
    first = restore(built.request(older), lambda _: None)
    made: list[Path] = []

    def make(path: Path) -> object:
        made.append(path)
        return built.request(path, other=True)

    undone = undo_restore(built.state, make, lambda _: None)  # pyright: ignore[reportArgumentType]
    assert made == [first.pre_restore]
    assert events(built.ledger) == current
    assert undone.pre_restore is not None
    assert undone.pre_restore != first.pre_restore
    assert logs.one("restore.undone")["message"] == (
        f"Undid the last restore from {first.pre_restore}: 8 events; the pre-restore backup is "
        f"{undone.pre_restore}."
    )


def test_undo_with_nothing_to_undo_is_refused(built: Built) -> None:
    (built.state / "backups").mkdir()
    (built.state / "backups" / "acme-20261213T093000Z.horkos-backup").write_bytes(b"x")
    for state in (built.state, built.root / "nowhere"):
        with pytest.raises(BackupError) as caught:
            undo_restore(state, lambda path: built.request(path), lambda _: None)
        assert caught.value.code == "restore.nothing-to-undo"
        assert caught.value.what == f"There's no pre-restore backup in {state / 'backups'}."


def test_the_newest_pre_restore_backup_is_by_time_then_by_its_number(tmp_path: Path) -> None:
    folder = tmp_path / "backups"
    folder.mkdir()
    names = [
        "pre-restore-20261213T093000Z.horkos-backup",
        "pre-restore-20261213T093000Z-2.horkos-backup.age",
        "pre-restore-20261213T093000Z-10.horkos-backup",
        "pre-restore-20261212T235959Z-99.horkos-backup",
        "acme-20261231T000000Z.horkos-backup",
    ]
    for name in names:
        (folder / name).write_bytes(b"x")
    assert newest_pre_restore(tmp_path).name == "pre-restore-20261213T093000Z-10.horkos-backup"
    (folder / names[2]).unlink()
    (folder / "pre-restore-20261213T093000Z-x.horkos-backup").write_bytes(b"x")  # Not a -N.
    assert newest_pre_restore(tmp_path).name == "pre-restore-20261213T093000Z-2.horkos-backup.age"
