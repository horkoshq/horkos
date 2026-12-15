"""apply.py: the steps under the state lock once the preview is confirmed. The journal ends done
and the work is cleaned up; a folder with no ledger needs no pre-restore backup; backups.encrypt_to
encrypts the pre-restore backup; and an interrupt is rolled back and raised as it is, logged.
test_restore_safety.py covers a failure at each step and a failed rollback."""

from dataclasses import replace
from pathlib import Path

import pytest

from horkos.backups import apply as apply_module
from horkos.backups import journal as journal_module
from horkos.backups.age import kind
from horkos.backups.apply import run
from horkos.backups.journal import Journal
from horkos.backups.prepare import prepare
from horkos.state import LEDGER_NAME
from tests.backups.kit import Built, age_key, backup, build, events, state_bytes
from tests.log_kit import Logs


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path, events=5)


@pytest.fixture
def older(built: Built) -> Path:
    made = backup(built).path
    built.add(3)
    return made


def test_a_restore_writes_its_journal_at_each_step_and_ends_done(
    built: Built, older: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    written: list[tuple[str, tuple[str, ...]]] = []

    def watch(journal: Journal) -> None:
        written.append((journal.status, tuple(item.state for item in journal.items)))
        assert journal.folder.name == f".restore-{journal.id}"
        assert journal.backup == str(older)

    monkeypatch.setattr(journal_module, "AFTER_WRITE", watch)
    pre, _ = run(prepare(built.request(older)))
    assert pre is not None
    assert pre.name.startswith("pre-restore-")
    assert pre.parent.name == "backups"
    assert written == [
        ("swapping", ("pending", "pending", "pending")),
        ("swapping", ("moved-aside", "pending", "pending")),
        ("swapping", ("placed", "pending", "pending")),
        ("swapping", ("placed", "moved-aside", "pending")),
        ("swapping", ("placed", "placed", "pending")),
        ("swapping", ("placed", "placed", "moved-aside")),
        ("swapping", ("placed", "placed", "placed")),
        ("done", ("placed", "placed", "placed")),
    ]
    assert [e.seq for e in events(built.ledger)] == [1, 2, 3, 4, 5]
    assert not list(built.state.glob(".restore-*"))
    assert (
        not (built.state / f"{LEDGER_NAME}-wal").exists()
        or not (built.state / f"{LEDGER_NAME}-wal").stat().st_size
    )


def test_a_folder_with_no_ledger_needs_no_pre_restore_backup(built: Built, older: Path) -> None:
    for name in (LEDGER_NAME, f"{LEDGER_NAME}-wal", f"{LEDGER_NAME}-shm"):
        (built.state / name).unlink(missing_ok=True)
    assert run(prepare(built.request(older)))[0] is None
    assert [e.seq for e in events(built.ledger)] == [1, 2, 3, 4, 5]
    assert not list((built.state / "backups").glob("pre-restore-*"))


def test_the_pre_restore_backup_is_encrypted_to_the_configured_keys(
    built: Built, older: Path
) -> None:
    _, public = age_key(built.root)
    request = replace(built.request(older), encrypt_to=(public,))
    pre, _ = run(prepare(request))
    assert pre is not None
    assert pre.name.endswith(".horkos-backup.age")
    assert kind(pre) == "keys"


def test_an_interrupt_mid_swap_is_rolled_back_and_raised_as_it_is(
    built: Built, older: Path, monkeypatch: pytest.MonkeyPatch, logs: Logs
) -> None:
    before = state_bytes(built.state)

    def interrupted(*_: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(apply_module, "final_check", interrupted)
    with pytest.raises(KeyboardInterrupt):
        run(prepare(built.request(older)))
    assert state_bytes(built.state) == before
    assert not list(built.state.glob(".restore-*"))
    [pre] = (built.state / "backups").glob("pre-restore-*")
    fields = logs.one("restore.rolled_back")["fields"]
    assert fields == {
        "backup": str(older), "project": "acme-0a1b2c", "events": 5,
        "actions": ["removed the restored files", "put back project.json", "put back ledger.db"],
        "cause": "KeyboardInterrupt",
        "pre_restore": str(pre),
    }  # fmt: skip


def test_a_failure_before_the_journal_says_nothing_had_moved(
    built: Built, older: Path, monkeypatch: pytest.MonkeyPatch, logs: Logs
) -> None:
    def full(*_: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(apply_module, "checkpoint", full)
    with pytest.raises(apply_module.RestoreFailed) as caught:
        run(prepare(built.request(older)))
    assert caught.value.what.startswith("The restore failed: [Errno 28] No space left on device.")
    record = logs.one("restore.rolled_back")
    assert record["message"] == f"Rolled back the restore of {older}: nothing had been moved yet."
