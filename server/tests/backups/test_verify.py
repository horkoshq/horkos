"""verify: a backup passes only when every check in CHECKS does, in order, and the first that fails
is named. The ledger is extracted into the caller's work folder and checked there: whole, of a
schema this Horkos reads, passing the full check, and holding exactly what the manifest says."""

import hashlib
import json
import os
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest

from horkos.backups import Keys
from horkos.backups import contents as c
from horkos.backups.errors import BackupError, VerifyFailed
from horkos.backups.verify import CHECKS, open_plain, verify_backup
from horkos.secrets import SecretValue
from tests.backups.kit import Built, age_or_skip, backup, build, members, rebuilt
from tests.ledger.migrations.fakes import use_fake_versions


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path, events=5)


@pytest.fixture
def made(built: Built) -> Path:
    return backup(built).path


@pytest.fixture
def work(tmp_path: Path) -> Path:
    (tmp_path / "work").mkdir()
    return tmp_path / "work"


def failed(path: Path, work: Path) -> VerifyFailed:
    with pytest.raises(VerifyFailed) as caught:
        verify_backup(path, None, work)
    assert caught.value.what.startswith(f"The backup {path} failed the check {caught.value.check}")
    return caught.value


def with_ledger(made: Path, tamper: Callable[[sqlite3.Connection], object] | bytes) -> Path:
    """A copy of `made` whose ledger is changed by `tamper`, or is `tamper`'s bytes, with the
    manifest's entry for it made to match, so only the ledger checks can tell."""
    original = {info.name: data for info, data in members(made)}[c.LEDGER]
    if isinstance(tamper, bytes):
        data = tamper
    else:
        scratch = made.with_name("scratch.db")
        scratch.write_bytes(original)
        connection = sqlite3.connect(scratch, autocommit=True)
        try:
            tamper(connection)
        finally:
            connection.close()
        data = scratch.read_bytes()

    def edit(document: dict[str, object]) -> None:
        for entry in cast(list[dict[str, object]], document["files"]):
            if entry["path"] == c.LEDGER:
                entry.update(size=len(data), sha256=hashlib.sha256(data).hexdigest())

    return rebuilt(
        made, made.with_name("tampered.horkos-backup"), manifest=edit, change={c.LEDGER: data}
    )


def ledger_says(**facts: int | None) -> Callable[[dict[str, object]], None]:
    """An edit of the manifest's ledger facts."""

    def edit(document: dict[str, object]) -> None:
        cast(dict[str, object], document["ledger"]).update(facts)

    return edit


def test_a_sound_backup_passes_every_check_but_decrypt(made: Path, work: Path) -> None:
    verified = verify_backup(made, None, work)
    assert verified.checks == tuple(name for name in CHECKS if name != "decrypt")
    assert (verified.path, verified.plain, verified.encrypted) == (made, made, False)
    assert verified.manifest.ledger.events == 5
    assert [each.name for each in work.iterdir()] == ["ledger.db"]  # Only in the work folder.


def test_the_checks_run_in_order_from_decrypt_to_the_ledgers_facts() -> None:
    assert next(iter(CHECKS)) == "decrypt"
    assert list(CHECKS)[-1] == "ledger-matches"
    assert all(text.endswith(".") for text in CHECKS.values())


def test_no_file_there_is_not_found(tmp_path: Path, work: Path) -> None:
    for path in (tmp_path / "gone.horkos-backup", work):
        with pytest.raises(BackupError) as caught:
            verify_backup(path, None, work)
        assert caught.value.code == "backup.not-found"
        assert caught.value.what == f"There's no backup at {path}."


def test_an_encrypted_backup_without_a_key_says_so_and_is_left_alone(
    tmp_path: Path, work: Path
) -> None:
    sealed = tmp_path / "sealed.horkos-backup.age"
    sealed.write_bytes(b"age-encryption.org/v1\n-> X25519 abc\n")
    with pytest.raises(BackupError) as caught:
        verify_backup(sealed, None, work)
    assert caught.value.code == "backup.encrypted-needs-key"
    assert "--identity FILE" in caught.value.fix
    assert "--passphrase-stdin" in caught.value.fix
    assert list(work.iterdir()) == []


def test_a_plain_backup_is_its_own_plain_archive(made: Path, work: Path) -> None:
    assert open_plain(made, Keys(passphrase=SecretValue("unused")), work) == (made, False)


def test_an_encrypted_backup_is_decrypted_into_the_work_folder_and_checked(
    built: Built, work: Path
) -> None:
    age_or_skip()
    keys = Keys(passphrase=SecretValue("pp-" + os.urandom(8).hex()))
    sealed = backup(built, keys).path
    verified = verify_backup(sealed, keys, work)
    assert verified.encrypted
    assert verified.checks == tuple(CHECKS)
    assert verified.plain == work / "plain.tar.gz"
    assert verified.plain.is_file()


def test_a_ledger_sqlite_cant_read_fails_ledger_integrity(made: Path, work: Path) -> None:
    error = failed(with_ledger(made, b"not a database" * 400), work)
    assert (error.check, error.detail) == (
        "ledger-integrity",
        "SQLite can't read it: file is not a database.",
    )


def test_a_database_that_isnt_a_ledger_fails_ledger_checks(made: Path, work: Path) -> None:
    def other(connection: sqlite3.Connection) -> None:
        connection.execute("DROP TABLE events")

    error = failed(with_ledger(made, other), work)
    assert error.check == "ledger-checks"
    assert "isn't a ledger" in error.detail


def test_a_ledger_from_a_newer_horkos_fails_schema_version(made: Path, work: Path) -> None:
    newer = with_ledger(made, lambda connection: connection.execute("PRAGMA user_version = 2"))
    error = failed(newer, work)
    assert (error.check, error.detail) == (
        "schema-version",
        "the ledger is version 2, from a newer Horkos; this one reads 1.",
    )
    said = rebuilt(
        made, made.with_name("said.horkos-backup"), manifest=ledger_says(schema_version=2)
    )
    (work / "said").mkdir()
    assert failed(said, work / "said").check == "schema-version"  # Either one newer refuses.


def test_a_ledger_that_fails_the_full_check_fails_ledger_checks(made: Path, work: Path) -> None:
    extra = with_ledger(made, lambda connection: connection.execute("CREATE TABLE extra (x)"))
    error = failed(extra, work)
    assert (error.check, error.detail) == (
        "ledger-checks",
        "The table extra isn't part of the ledger's schema. (table extra)",
    )


@pytest.mark.parametrize(("key", "value"), [("events", 4), ("last_seq", 9), ("last_time", None)])
def test_a_ledger_other_than_the_manifest_says_fails_ledger_matches(
    made: Path, work: Path, key: str, value: int | None
) -> None:
    other = rebuilt(
        made, made.with_name("other.horkos-backup"), manifest=ledger_says(**{key: value})
    )
    error = failed(other, work)
    assert error.check == "ledger-matches"
    assert error.detail.startswith("the ledger holds 5 events to seq 5; the manifest says ")


def test_an_older_ledger_passes_since_the_server_migrates_it(
    made: Path, work: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_fake_versions(monkeypatch)
    for module in ("verify", "snapshot"):
        monkeypatch.setattr(f"horkos.backups.{module}.SCHEMA_VERSION", 3)
    assert json.loads(members(made)[0][1])["ledger"]["schema_version"] == 1
    assert verify_backup(made, None, work).manifest.ledger.schema_version == 1
