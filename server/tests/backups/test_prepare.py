"""prepare.py: the restore's first step, which touches nothing in the state folder. A restore a
crash left is rolled back first, so the preview reads the state as it really is; the current
ledger's numbers are read, or none when there's no ledger; a held lock and any failure along the
way leave no work folder behind."""

from pathlib import Path

import pytest

from horkos.backups import prepare as prepare_module
from horkos.backups.errors import BackupError
from horkos.backups.journal import Item, Journal, swap
from horkos.backups.prepare import locked, prepare
from horkos.backups.snapshot import read_facts
from horkos.output import ExitCode
from horkos.state import StateLocked
from tests.backups.kit import Built, backup, build, state_bytes
from tests.log_kit import Logs


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path, events=5)


@pytest.fixture
def older(built: Built) -> Path:
    made = backup(built).path
    built.add(3)
    return made


def work_folders(state: Path) -> list[Path]:
    return list(state.glob(".horkos-work-*"))


def test_a_prepared_restore_has_the_verified_backup_and_the_current_numbers(
    built: Built, older: Path
) -> None:
    before = state_bytes(built.state)
    prepared = prepare(built.request(older))
    assert prepared.verified.path == older
    assert prepared.verified.manifest.ledger.events == 5
    assert prepared.current == read_facts(built.ledger)
    assert prepared.current is not None
    assert prepared.current.events == 8
    assert prepared.work.parent == built.state
    assert prepared.work.is_dir()
    assert state_bytes(built.state) == before
    assert not list((built.state / "backups").glob("pre-restore-*"))


def test_a_folder_without_a_ledger_has_no_current_numbers(built: Built, older: Path) -> None:
    built.ledger.unlink()
    assert prepare(built.request(older)).current is None


def test_a_restore_a_crash_left_is_rolled_back_before_the_preview(
    built: Built, older: Path, logs: Logs
) -> None:
    before = state_bytes(built.state)
    folder = built.state / ".restore-0a1b2c3d"
    (folder / "staged").mkdir(parents=True)
    (folder / "staged" / "ledger.db").write_bytes(older.read_bytes()[:100])
    left = Journal(folder, "0a1b2c3d", str(older), "", [Item("ledger.db", True)])
    left.write()
    swap(left, built.state, lambda _: None)  # The swap finished; the final check never ran.
    assert state_bytes(built.state) != before
    prepared = prepare(built.request(older))
    assert state_bytes(built.state) == before
    assert not list(built.state.glob(".restore-*"))
    assert prepared.current is not None
    assert prepared.current.events == 8
    assert logs.one("restore.recovered")["fields"]["restore_id"] == "0a1b2c3d"  # pyright: ignore[reportIndexIssue]


def test_a_held_lock_is_refused_with_how_to_stop_it(
    built: Built, older: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def taken(state: Path, purpose: str) -> object:
        raise StateLocked(state, None)

    monkeypatch.setattr(prepare_module.StateLock, "acquire", taken)
    with pytest.raises(BackupError) as caught, locked(built.state):
        pass
    assert (caught.value.code, caught.value.exit_code) == ("state.locked", ExitCode.REFUSED)
    assert caught.value.fix.startswith("stop it first with horkos stop, then restore.")
    (built.state / ".restore-0a1b2c3d").mkdir()  # A leftover needs the lock to recover.
    with pytest.raises(BackupError, match=caught.value.what):
        prepare(built.request(older))
    assert not work_folders(built.state)


def test_a_backup_that_isnt_there_leaves_no_work_folder(built: Built) -> None:
    with pytest.raises(BackupError) as caught:
        prepare(built.request(built.root / "missing.horkos-backup"))
    assert caught.value.code == "backup.not-found"
    assert not work_folders(built.state)


def test_an_interrupt_while_verifying_leaves_no_work_folder(
    built: Built, older: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupted(*_: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(prepare_module, "verify_backup", interrupted)
    with pytest.raises(KeyboardInterrupt):
        prepare(built.request(older))
    assert not work_folders(built.state)


def test_a_damaged_backup_leaves_no_work_folder(built: Built, older: Path) -> None:
    cut = built.root / "cut.horkos-backup"
    cut.write_bytes(older.read_bytes()[:200])
    with pytest.raises(BackupError) as caught:
        prepare(built.request(cut))
    assert caught.value.code == "backup.verify-failed"
    assert not work_folders(built.state)


def test_another_projects_backup_is_described_in_the_refusal(tmp_path: Path, built: Built) -> None:
    other = build(tmp_path / "other", events=1, name="other-9f9f9f")
    with pytest.raises(BackupError) as caught:
        prepare(built.request(backup(other).path))
    assert caught.value.what == (
        "The backup is of another project, other-9f9f9f; this one is acme-0a1b2c."
    )
    assert not work_folders(built.state)
    assert prepare(built.request(backup(other).path, other=True)).verified.manifest.project.id == (
        "other-9f9f9f"
    )
