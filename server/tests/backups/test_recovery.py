"""recovery.py: what the next command to take the state lock does with a restore's leftovers. An
unfinished swap is rolled back, checked and logged; a done or rolled-back journal and a folder
with none are removed; a rollback or check that fails stops the lock, and leaves the folder."""

from pathlib import Path

import pytest

from horkos.backups import recovery
from horkos.backups.journal import Item, Journal, Status, swap
from horkos.backups.recovery import RecoveryFailed, recover_restore
from horkos.ledger import LedgerError
from tests.backups.kit import Built, build, state_bytes
from tests.log_kit import Logs


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path, events=3)


def journal(built: Built, name: str, status: Status = "swapping", pre: str = "/b/pre") -> Journal:
    """A restore of a new ledger and project.json, staged, its journal written with `status`."""
    folder = built.state / f".restore-{name}"
    (folder / "staged").mkdir(parents=True)
    (folder / "staged" / "ledger.db").write_bytes(b"the backup's ledger")
    (folder / "staged" / "project.json").write_bytes(b"{}")
    items = [Item("ledger.db", True), Item("project.json", True)]
    found = Journal(folder, name, f"/b/{name}.horkos-backup", pre, items, status)
    found.write()
    return found


def test_a_swap_stopped_part_way_is_rolled_back_and_logged(built: Built, logs: Logs) -> None:
    before = state_bytes(built.state)
    stopped = journal(built, "0a1b2c3d")

    def crash(item: Item) -> None:
        if item.name == "project.json":
            raise OSError("stop here")

    with pytest.raises(OSError, match="stop here"):
        swap(stopped, built.state, crash)
    assert state_bytes(built.state) != before
    [line] = recover_restore(built.state)
    assert line == (
        "Rolled back the restore of /b/0a1b2c3d.horkos-backup, which stopped part way: put back "
        "project.json, put back ledger.db. The pre-restore backup is /b/pre."
    )
    assert state_bytes(built.state) == before
    assert not list(built.state.glob(".restore-*"))
    record = logs.one("restore.recovered")
    assert record["message"] == line
    assert record["fields"] == {
        "backup": "/b/0a1b2c3d.horkos-backup", "restore_id": "0a1b2c3d", "pre_restore": "/b/pre",
        "actions": ["put back project.json", "put back ledger.db"], "folder": str(built.state),
    }  # fmt: skip


def test_a_swap_that_moved_nothing_yet_says_so(built: Built, logs: Logs) -> None:
    before = state_bytes(built.state)
    journal(built, "0a1b2c3d", pre="")
    assert recover_restore(built.state) == [
        "Rolled back the restore of /b/0a1b2c3d.horkos-backup, which stopped part way: nothing "
        "had been moved yet. The pre-restore backup is not needed."
    ]
    assert state_bytes(built.state) == before
    assert logs.one("restore.recovered")["fields"]["actions"] == []  # pyright: ignore[reportIndexIssue]


def test_finished_and_unwritten_leftovers_are_removed_without_a_word(
    built: Built, logs: Logs
) -> None:
    before = state_bytes(built.state)
    journal(built, "done", "done")
    journal(built, "rolled", "rolled-back")
    (built.state / ".restore-unwritten" / "staged").mkdir(parents=True)
    (built.state / ".restore-not-a-folder").write_bytes(b"someone's file")
    assert recover_restore(built.state) == []
    assert state_bytes(built.state) == before
    assert [p.name for p in built.state.glob(".restore-*")] == [".restore-not-a-folder"]
    assert logs.events("restore.recovered") == []


def test_no_leftovers_means_nothing_to_do(built: Built) -> None:
    before = state_bytes(built.state)
    assert recover_restore(built.state) == []
    assert state_bytes(built.state) == before


def test_a_rolled_back_state_without_a_ledger_needs_no_check(built: Built) -> None:
    """A restore into a folder that had no ledger: the rollback removes the placed one."""
    built.ledger.unlink()
    folder = built.state / ".restore-0a1b2c3d"
    (folder / "staged").mkdir(parents=True)
    placed = Journal(folder, "0a1b2c3d", "/b/x", "", [Item("ledger.db", False, "placed")])
    placed.write()
    built.ledger.write_bytes(b"the restored ledger, not yet checked")
    assert recover_restore(built.state)[0].endswith(
        "stopped part way: removed the restored ledger.db. The pre-restore backup is not needed."
    )
    assert not built.ledger.exists()


def test_a_rollback_that_fails_stops_the_lock_and_keeps_the_folder(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    journal(built, "0a1b2c3d")

    def broken(*_: object) -> list[str]:
        raise PermissionError("read-only file system")

    monkeypatch.setattr(recovery, "roll_back", broken)
    with pytest.raises(RecoveryFailed) as caught:
        recover_restore(built.state)
    assert str(caught.value) == (
        "a restore stopped part way and couldn't be rolled back (read-only file system). Its "
        f"files are in {built.state / '.restore-0a1b2c3d'}; the pre-restore backup is /b/pre"
    )
    assert isinstance(caught.value, OSError)
    assert caught.value.code == "state.cant-lock"
    assert (built.state / ".restore-0a1b2c3d" / "journal.json").is_file()


def test_a_ledger_put_back_that_fails_its_check_stops_the_lock(built: Built) -> None:
    journal(built, "0a1b2c3d", pre="")
    built.ledger.write_bytes(b"not a ledger at all" * 100)
    with pytest.raises(RecoveryFailed, match="isn't a ledger") as caught:
        recover_restore(built.state)
    assert isinstance(caught.value.__cause__, LedgerError)
    assert str(caught.value).endswith("the pre-restore backup is not needed")
    assert (built.state / ".restore-0a1b2c3d").is_dir()


def test_a_damaged_ledger_put_back_stops_the_lock(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    journal(built, "0a1b2c3d")

    def damaged(*_: object) -> None:
        raise LedgerError("SQLite's quick check found 'row 3 missing'.")

    monkeypatch.setattr(recovery, "quick_check", damaged)
    with pytest.raises(RecoveryFailed, match="row 3 missing"):
        recover_restore(built.state)
    assert (built.state / ".restore-0a1b2c3d").is_dir()
