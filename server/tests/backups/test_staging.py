"""staging.py: the restore's files extracted and checked again before the swap, project.json
pointed at this state folder's config, the room needed, the current ledger's WAL folded in, and
the final check of the ledger once it's in place."""

import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

import pytest

from horkos.backups import staging
from horkos.backups.errors import BackupError, VerifyFailed
from horkos.backups.journal import Item
from horkos.backups.manifest import LedgerFacts
from horkos.backups.staging import checkpoint, drop_wal, final_check, stage
from horkos.backups.verify import Verified, verify_backup
from horkos.ledger import LedgerError, LedgerStore
from horkos.state import LEDGER_NAME
from horkos.state.projects import Project, read_project, write_project
from tests.backups.kit import NOW, Built, backup, build, events
from tests.ledger.helpers import fill

THEN = datetime(2025, 6, 1, 8, 0, tzinfo=UTC)


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path, events=4)


def verified(built: Built) -> Verified:
    work = built.root / "work"
    work.mkdir(exist_ok=True)
    return verify_backup(backup(built).path, None, work)


def test_another_projects_backup_keeps_this_folders_config_and_attach_time(
    tmp_path: Path, built: Built
) -> None:
    other = build(tmp_path / "other", events=2, name="other-9f9f9f")
    write_project(Project(other.state, other.config, "Other", THEN, THEN))
    staged = built.state / ".restore-1" / "staged"
    staged.mkdir(parents=True)
    assert stage(verified(other), staged, built.state)[0] == [LEDGER_NAME, "project.json", "files"]
    assert len(events(staged / LEDGER_NAME)) == 2
    found = read_project(staged)
    assert found == Project(staged, built.config, "Other", THEN, NOW)
    assert sorted(p.name for p in staged.iterdir()) == ["files", LEDGER_NAME, "project.json"]


def test_without_a_current_project_json_only_the_ledger_is_swapped(built: Built) -> None:
    made = verified(built)
    (built.state / "project.json").unlink()
    staged = built.state / "staged"
    staged.mkdir()
    assert stage(made, staged, built.state)[0] == [LEDGER_NAME, "files"]
    assert sorted(p.name for p in staged.iterdir()) == ["files", LEDGER_NAME]


def test_a_backup_without_project_json_swaps_only_the_ledger(built: Built) -> None:
    (built.state / "project.json").unlink()
    made = verified(built)
    write_project(Project(built.state, built.config, "Acme", NOW, NOW))
    staged = built.state / "staged"
    staged.mkdir()
    assert stage(made, staged, built.state)[0] == [LEDGER_NAME, "files"]


def damaged(_: Path) -> list[str]:
    return ["page 7 is damaged"]


def other_facts(_: Path) -> LedgerFacts:
    return LedgerFacts(1, 99, 1, 99, None)


class Usage(NamedTuple):
    total: int
    used: int
    free: int


def test_a_disk_without_room_for_the_backup_is_refused_before_writing(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = verified(built)
    total = sum(each.size for each in made.manifest.files)
    free = [total - 1]

    def usage(_: object) -> Usage:
        return Usage(10**9, 0, free[0])

    monkeypatch.setattr(staging.shutil, "disk_usage", usage)
    staged = built.state / "staged"
    staged.mkdir()
    with pytest.raises(BackupError) as caught:
        stage(made, staged, built.state)
    assert caught.value.code == "restore.no-room"
    assert caught.value.what == (
        f"The disk holding {built.state} has less room than the backup's {total} bytes."
    )
    assert not list(staged.iterdir())
    free[0] = total
    assert stage(made, staged, built.state)[0]


@pytest.mark.parametrize("problem", ["integrity", "facts"])
def test_a_staged_ledger_that_differs_from_the_verified_one_is_refused(
    built: Built, monkeypatch: pytest.MonkeyPatch, problem: str
) -> None:
    made = verified(built)
    if problem == "integrity":
        monkeypatch.setattr(staging, "integrity", damaged)
    else:
        monkeypatch.setattr(staging, "read_facts", other_facts)
    staged = built.state / "staged"
    staged.mkdir()
    with pytest.raises(VerifyFailed) as caught:
        stage(made, staged, built.state)
    assert caught.value.check == "ledger-checks"
    assert caught.value.detail == ("page 7 is damaged" if problem == "integrity" else "it differs")


def test_checkpoint_folds_the_wal_into_the_ledger(built: Built) -> None:
    keep = sqlite3.connect(built.ledger)  # Holds the WAL open, so closing the store can't fold it.
    keep.execute("SELECT 1 FROM sqlite_master").fetchall()
    try:
        with LedgerStore.open(built.ledger) as store:
            fill(store, 3)
        wal = built.state / f"{LEDGER_NAME}-wal"
        assert wal.stat().st_size > 0
        checkpoint(built.ledger)
        assert wal.stat().st_size == 0
    finally:
        keep.close()
    alone = built.root / "alone.db"
    shutil.copyfile(built.ledger, alone)
    assert len(events(alone)) == 7  # ledger.db alone holds every event.


def test_checkpoint_of_no_ledger_does_nothing(tmp_path: Path) -> None:
    checkpoint(tmp_path / LEDGER_NAME)
    assert not list(tmp_path.iterdir())


def test_drop_wal_removes_the_empty_wal_and_shm_of_the_ledger_only(tmp_path: Path) -> None:
    wal, shm = tmp_path / f"{LEDGER_NAME}-wal", tmp_path / f"{LEDGER_NAME}-shm"
    wal.write_bytes(b"")
    shm.write_bytes(b"index")
    drop_wal(tmp_path, Item("project.json", True))
    assert wal.exists()
    assert shm.exists()
    drop_wal(tmp_path, Item(LEDGER_NAME, True))
    assert not wal.exists()
    assert not shm.exists()
    drop_wal(tmp_path, Item(LEDGER_NAME, False))  # Neither there: nothing to do.


def test_drop_wal_refuses_a_wal_that_still_holds_changes(tmp_path: Path) -> None:
    (tmp_path / f"{LEDGER_NAME}-wal").write_bytes(b"a frame not yet folded in")
    with pytest.raises(BackupError) as caught:
        drop_wal(tmp_path, Item(LEDGER_NAME, True))
    assert caught.value.code == "restore.failed-rolled-back"
    assert (tmp_path / f"{LEDGER_NAME}-wal").read_bytes() == b"a frame not yet folded in"


def test_the_final_check_passes_the_ledger_the_manifest_describes(built: Built) -> None:
    final_check(built.ledger, verified(built).manifest)


def test_the_final_check_refuses_a_ledger_with_other_numbers(built: Built) -> None:
    manifest = verified(built).manifest
    built.add(1)
    with pytest.raises(VerifyFailed) as caught:
        final_check(built.ledger, manifest)
    assert (caught.value.check, caught.value.detail) == (
        "ledger-matches",
        "the restored ledger differs.",
    )


def test_the_final_check_refuses_a_damaged_ledger(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    def damaged(*_: object) -> None:
        raise LedgerError("SQLite's quick check found 'row 3 missing'.")

    monkeypatch.setattr(staging, "quick_check", damaged)
    with pytest.raises(VerifyFailed) as caught:
        final_check(built.ledger, verified(built).manifest)
    assert caught.value.check == "ledger-checks"
    assert caught.value.detail == "SQLite's quick check found 'row 3 missing'."
