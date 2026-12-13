"""Encryption when no one is there: keys mode makes a backup the matching identity verifies;
passphrase mode reads the secret and never prompts; a missing secret is a clear error; and the
passphrase is in no log, status file or output."""

import getpass
import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.backups.automatic.checks import encryption_words, keys_for
from horkos.backups.automatic.run import run_scheduled
from horkos.backups.automatic.status_file import read_status
from horkos.backups.contents import AUTO_STATUS
from horkos.backups.disk import work_folder
from horkos.backups.encrypt import Keys
from horkos.backups.verify import verify_backup
from horkos.config import AutomaticBackups
from horkos.secrets import backends, keychain
from tests.backups.automatic.kit import Clock, clock, job_of
from tests.backups.kit import Built, age_key, age_or_skip, build
from tests.log_kit import Logs

__all__ = ["clock"]
VARIABLE = "HORKOS_SECRET_BACKUP_PASSPHRASE"
WORDS = "correct horse battery staple 7f3a"


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch: pytest.MonkeyPatch) -> None:
    """No keychain and no HORKOS_SECRET_ variable, and a prompt that fails the test if asked."""
    for name in list(os.environ):
        if name.upper().startswith(("HORKOS_SECRET_", "PYTHON_KEYRING_BACKEND")):
            monkeypatch.delenv(name)
    monkeypatch.setattr(keychain, "ALLOWED", {})
    monkeypatch.setattr(backends, "ALLOWED", {})
    monkeypatch.setattr(backends, "ADMITTED_FOR_TESTS", {})

    def never(prompt: str = "") -> str:
        raise AssertionError(f"an automatic run asked: {prompt}")

    monkeypatch.setattr(getpass, "getpass", never)


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path)


def test_keys_mode_makes_a_backup_the_matching_identity_verifies(
    built: Built, clock: Clock, tmp_path: Path
) -> None:
    identity, public = age_key(tmp_path)
    job = job_of(built, named=False, encrypt_to=(public,))
    made = run_scheduled(job, now=clock).made
    assert made is not None
    assert made.path.name.endswith(".horkos-backup.age")
    assert verify_backup(made.path, Keys(identities=(identity,)), work_folder(tmp_path)).encrypted
    assert encryption_words(job.auto, job.encrypt_to) == "Encrypted to 1 age key."


def test_passphrase_mode_reads_the_secret_never_prompts_and_never_shows_it(
    built: Built, clock: Clock, tmp_path: Path, logs: Logs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The danger: the passphrase in a log, the status file or a command's output, where anyone
    with the logs reads every backup."""
    age_or_skip()
    monkeypatch.setenv(VARIABLE, WORDS)
    job = job_of(built, named=False, encrypt="passphrase")
    made = run_scheduled(job, now=clock).made
    assert made is not None
    assert made.encrypted
    verify_backup(made.path, keys_for(job.auto, (), built.project.id), work_folder(tmp_path))
    from horkos.cli import app

    monkeypatch.chdir(tmp_path)
    shown = CliRunner().invoke(app, ["backup", "auto", "--json"])
    places = [logs.text, (built.state / AUTO_STATUS).read_text(encoding="utf-8"),
              shown.stdout, shown.stderr]  # fmt: skip
    places += [path.read_text(encoding="utf-8", errors="replace")
               for path in logs.folder.rglob("*") if path.is_file()]  # fmt: skip
    for text in places:
        assert WORDS not in text
        assert WORDS.split()[0] + " " + WORDS.split()[1] not in text


def test_a_missing_passphrase_secret_is_a_clear_error_with_its_fix(
    built: Built, clock: Clock, logs: Logs
) -> None:
    job = job_of(built, named=False, encrypt="passphrase")
    outcome = run_scheduled(job, now=clock)
    assert (outcome.outcome, outcome.reason) == ("failed", "no-passphrase")
    record = logs.one("backup.auto_failed")
    assert record["error"]["code"] == "backup.auto-no-passphrase"  # type: ignore[index]
    assert "horkos secret set backup-passphrase" in str(record["error"]["fix"])  # type: ignore[index]
    assert list(job.place.folder.iterdir()) == []


def test_without_encrypt_it_is_keys_when_encrypt_to_is_set_else_none() -> None:
    auto = AutomaticBackups()
    assert keys_for(auto, (), None) is None
    assert keys_for(auto, ("age1x",), None) == Keys(recipients=("age1x",))
    assert keys_for(AutomaticBackups(encrypt="none"), ("age1x",), None) is None
    assert encryption_words(auto, ()) == "Not encrypted."
    words = encryption_words(AutomaticBackups(encrypt="passphrase"), ())
    assert words == "Encrypted with the passphrase in the secret backup-passphrase."
    assert encryption_words(auto, ("a", "b")) == "Encrypted to 2 age keys."


def test_two_same_named_projects_encrypting_to_one_folder_keep_each_others_backups(
    built: Built, clock: Clock, tmp_path: Path
) -> None:
    """The danger: a laptop's and a desktop's Acme on one backup disk, deleting each other's
    encrypted backups, which share a slug and whose manifests can't be read."""
    identity, public = age_key(tmp_path)
    shared = tmp_path / "shared"
    shared.mkdir()
    twin = build(tmp_path / "desktop", name="acme-9b21c3")
    jobs = [job_of(each, shared, encrypt_to=(public,), keep_last=1) for each in (built, twin)]
    made: dict[str, list[str]] = {"laptop": [], "desktop": []}
    for _ in range(4):
        for who, job, project in zip(made, jobs, (built, twin), strict=True):
            project.add(1)
            done = run_scheduled(job, now=clock)
            assert done.made is not None
            made[who].append(done.made.path.name)
            clock.advance(minutes=1)
        clock.advance(days=1)
    left = sorted(each.name for each in shared.iterdir())
    assert left == sorted([made["laptop"][-1], made["desktop"][-1]])
    assert verify_backup(shared / made["desktop"][-1], Keys(identities=(identity,)),
                         work_folder(tmp_path)).encrypted  # fmt: skip
    status = read_status(built.state)
    assert status is not None
    assert status.encrypted_made == (made["laptop"][-1],)
