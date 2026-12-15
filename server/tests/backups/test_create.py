"""Making a backup: no partial backup ever has a final name. It's written as .<name>.partial,
verified, and only then renamed; any failure removes the partial file and the work folder and says
nothing was changed. backup.lock makes a second backup wait. --output - sends the verified bytes."""

import io
import os
import threading
import time
from pathlib import Path
from typing import cast

import pytest

from horkos.backups import Keys, Target, create_backup
from horkos.backups import contents as c
from horkos.backups.age import kind
from horkos.backups.errors import BackupCancelled, BackupError, VerifyFailed
from horkos.backups.lock import LOCK
from horkos.backups.verify import CHECKS, Verified, verify_backup
from horkos.secrets import SecretValue
from horkos.state.lock import open_lock_file, try_lock
from tests.backups.kit import Built, age_key, age_or_skip, build, members
from tests.log_kit import Logs


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path, events=6)


def make(built: Built, target: Target, keys: Keys | None = None, **options: bool) -> Verified:
    return create_backup(built.sources(**options), built.project, target, keys)


def fields(record: dict[str, object]) -> dict[str, object]:
    """A log record's own fields."""
    found = record["fields"]
    assert isinstance(found, dict)
    return cast(dict[str, object], found)


def leftovers(built: Built, folder: Path) -> list[str]:
    """Anything a backup leaves that it shouldn't: a partial file, or a work folder."""
    partial = list(folder.glob(".*.partial")) if folder.is_dir() else []
    return [each.name for each in [*partial, *built.state.glob(".horkos-work-*")]]


def test_a_backup_is_verified_then_given_its_final_name(built: Built, logs: Logs) -> None:
    folder = built.root / "backups"
    made = make(built, Target(folder, prefix="acme"))
    assert made.path.parent == folder
    assert made.path.name.startswith("acme-")
    assert made.path.name.endswith(".horkos-backup")
    assert [each.name for each in folder.iterdir()] == [made.path.name]
    assert leftovers(built, folder) == []
    assert made.checks == tuple(name for name in CHECKS if name != "decrypt")
    assert not made.encrypted
    assert made.manifest.ledger.events == 6
    assert made.manifest.project == built.project
    assert made.manifest.includes_config
    assert not made.manifest.includes_logs
    assert verify_backup(made.path, None, built.root).manifest == made.manifest
    record = fields(logs.one("backup.created"))
    assert (
        logs.one("backup.created")["message"]
        == f"Backed up 6 events and no files to {made.path}, verified."
    )
    assert (record["path"], record["project"], record["events"], record["last_seq"]) == (
        str(made.path), built.state.name, 6, 6,
    )  # fmt: skip
    assert record["encrypted"] is False
    assert isinstance(record["duration_s"], float)


def test_the_manifest_says_what_the_options_included(built: Built) -> None:
    (built.state / "logs").mkdir()
    (built.state / "logs" / "horkos.jsonl").write_text("{}\n", encoding="utf-8")
    made = make(built, Target(built.root / "b", name="with-logs.horkos-backup"), with_config=False,
                with_logs=True)  # fmt: skip
    assert made.path.name == "with-logs.horkos-backup"
    assert not made.manifest.includes_config
    assert made.manifest.includes_logs
    names = [info.name for info, _ in members(made.path)]
    assert names == [c.MANIFEST, c.LEDGER, c.PROJECT, "logs/horkos.jsonl", c.DIGEST]


def test_to_stdout_the_verified_bytes_are_sent_and_no_file_is_kept(
    built: Built, logs: Logs
) -> None:
    out, folder = io.BytesIO(), built.root / "backups"
    made = make(built, Target(folder, prefix="acme", stdout=out))
    assert not folder.exists()  # Stdout needs no folder: none is made.
    assert leftovers(built, built.root) == []
    (built.root / "sent.horkos-backup").write_bytes(out.getvalue())
    assert (
        verify_backup(built.root / "sent.horkos-backup", None, built.root).manifest == made.manifest
    )
    assert fields(logs.one("backup.created"))["path"] == "stdout"


def test_an_encrypted_backup_is_verified_with_the_keys_that_made_it(
    built: Built, logs: Logs
) -> None:
    age_or_skip()
    passphrase = Keys(passphrase=SecretValue("pp-" + os.urandom(8).hex()))
    locked = make(built, Target(built.root / "b", prefix="acme"), passphrase)
    assert locked.path.name.endswith(".horkos-backup.age")
    assert kind(locked.path) == "passphrase"
    assert locked.encrypted
    assert locked.checks == tuple(CHECKS)
    _, public = age_key(built.root)
    out = io.BytesIO()
    sent = make(
        built, Target(built.root / "c", prefix="acme", stdout=out), Keys(recipients=(public,))
    )
    assert sent.encrypted
    assert out.getvalue().startswith(b"age-encryption.org/v1\n")
    assert not (built.root / "c").exists()
    assert leftovers(built, built.root / "b") == []
    assert [fields(each)["encrypted"] for each in logs.events("backup.created")] == [True, True]


def test_a_name_that_is_taken_is_never_written_over(built: Built) -> None:
    folder = built.root / "b"
    folder.mkdir()
    (folder / "taken.horkos-backup").write_bytes(b"someone else's")
    with pytest.raises(BackupError) as caught:
        make(built, Target(folder, name="taken.horkos-backup"))
    assert caught.value.code == "backup.failed"
    assert caught.value.fix.endswith("Nothing was changed.")
    assert "exists already" in caught.value.what
    assert (folder / "taken.horkos-backup").read_bytes() == b"someone else's"
    assert leftovers(built, folder) == []


def test_a_folder_that_cant_be_written_fails_with_nothing_left(built: Built) -> None:
    (built.root / "a-file").write_bytes(b"x")
    with pytest.raises(BackupError) as caught:
        make(built, Target(built.root / "a-file", prefix="acme"))
    assert caught.value.what.startswith("The backup failed: ")
    assert caught.value.fix.startswith("check that the disk has room")
    assert leftovers(built, built.root) == []


def test_a_missing_ledger_fails_naming_it(built: Built) -> None:
    built.ledger.unlink()
    with pytest.raises(BackupError) as caught:
        make(built, Target(built.root / "b", prefix="acme"))
    assert caught.value.what == f"The backup failed: There's no ledger at {built.ledger}."
    assert leftovers(built, built.root / "b") == []


def test_a_backup_that_fails_verification_never_gets_its_final_name(
    built: Built, monkeypatch: pytest.MonkeyPatch, logs: Logs
) -> None:
    def broken(path: Path, keys: Keys | None, work: Path) -> Verified:
        assert path.name.endswith(".partial")
        assert path.is_file()
        raise VerifyFailed("members", "state/ledger.db is missing.", str(path))

    monkeypatch.setattr("horkos.backups.create.verify_backup", broken)
    folder = built.root / "b"
    with pytest.raises(VerifyFailed):
        make(built, Target(folder, prefix="acme"))
    assert list(folder.iterdir()) == []
    assert leftovers(built, folder) == []
    assert logs.events("backup.created") == []


def test_a_second_backup_waits_for_the_first(built: Built) -> None:
    fd = open_lock_file(built.state, create=True, name=LOCK)
    assert try_lock(fd)  # Another backup, running.
    released = threading.Event()

    def finish() -> None:
        time.sleep(0.3)
        released.set()
        os.close(fd)

    other = threading.Thread(target=finish)
    started = time.monotonic()
    other.start()
    try:
        made = make(built, Target(built.root / "b", prefix="acme"))
    finally:
        other.join()
    assert released.is_set()
    assert made.path.is_file()
    assert time.monotonic() - started >= 0.3  # It waited, rather than running beside it.


@pytest.mark.parametrize(
    ("stage", "calls", "encrypted"),
    [
        ("the snapshot", 1, False),
        ("the archive", 2, False),
        ("encryption", 3, True),
        ("verification, before the rename", 3, False),
        ("verification, before the rename", 4, True),
    ],
)
def test_a_cancelled_backup_stops_at_the_next_stage_and_leaves_no_file(
    built: Built, tmp_path: Path, stage: str, calls: int, encrypted: bool
) -> None:
    """The danger: a stopping server leaving a file with a backup's name that isn't whole, or
    its temporary files behind (P1.1-8's cancelled)."""
    keys = None
    if encrypted:
        keys = Keys(recipients=(age_key(tmp_path)[1],))
    asked: list[int] = []

    def cancelled() -> bool:
        asked.append(1)
        return len(asked) == calls

    folder = tmp_path / "out"
    with pytest.raises(BackupCancelled) as raised:
        create_backup(built.sources(), built.project, Target(folder, prefix="acme"), keys,
                      cancelled)  # fmt: skip
    assert raised.value.after == stage
    assert raised.value.code == "backup.cancelled"
    assert not folder.exists() or list(folder.iterdir()) == []
    assert not list(built.state.glob(".horkos-work-*"))


def test_a_backup_never_cancelled_asks_at_every_stage_and_is_made(built: Built, tmp_path: Path,
                                                                 logs: Logs) -> None:  # fmt: skip
    asked: list[int] = []
    made = create_backup(built.sources(), built.project, Target(tmp_path, prefix="acme"), None,
                         lambda: bool(asked.append(1)))  # fmt: skip
    assert len(asked) == 3
    assert made.path.exists()
    assert fields(logs.one("backup.created"))["kind"] == "manual"
