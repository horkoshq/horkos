"""encrypt.py: a passphrase that reaches age only through its environment, public keys of either
kind with the throwaway key that lets Horkos check what it made, and every failure leaving no
file behind. Each passphrase use costs age's scrypt, about half a second, so there are few."""

import os
import stat
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest

from horkos.backups import encrypt as encrypt_module
from horkos.backups.age import kind
from horkos.backups.encrypt import Keys, decrypt, encrypt
from horkos.backups.errors import BackupError
from horkos.secrets import SecretValue
from tests.backups.kit import age_key, age_or_skip

PLAIN = b"a backup's bytes\n" * 100


@pytest.fixture
def plain(tmp_path: Path) -> Path:
    age_or_skip()
    path = tmp_path / "plain"
    path.write_bytes(PLAIN)
    return path


type Seen = list[tuple[list[str], dict[str, str]]]


@pytest.fixture
def seen(monkeypatch: pytest.MonkeyPatch) -> Seen:
    """Every command age.run starts, with the environment it gets."""
    calls: Seen = []
    real = cast("Callable[..., subprocess.CompletedProcess[bytes]]", subprocess.run)

    def watched(command: list[str], **options: Any) -> "subprocess.CompletedProcess[bytes]":
        calls.append((list(command), dict(options.get("env") or {})))
        return real(command, **options)

    monkeypatch.setattr("horkos.backups.age.subprocess.run", watched)
    return calls


def test_a_passphrase_reaches_age_only_in_its_environment(
    plain: Path, tmp_path: Path, seen: Seen, monkeypatch: pytest.MonkeyPatch
) -> None:
    words = "pp-" + os.urandom(12).hex()
    monkeypatch.setenv("HORKOS_SECRET_BACKUP_PASSPHRASE", words)
    keys = Keys(passphrase=SecretValue(words))
    assert encrypt(plain, tmp_path / "out.age", keys) is keys
    assert kind(tmp_path / "out.age") == "passphrase"
    decrypt(tmp_path / "out.age", tmp_path / "back", keys)
    assert (tmp_path / "back").read_bytes() == PLAIN
    ran = [(command, env) for command, env in seen if "-j" in command]
    assert [command[1:4] for command, _ in ran] == [
        ["-e", "-j", "batchpass"],
        ["-d", "-j", "batchpass"],
    ]
    assert all(env["AGE_PASSPHRASE"] == words for _, env in ran)
    assert not [arg for command, _ in seen for arg in command if words in arg]
    assert not [n for _, env in seen for n in env if n.upper().startswith("HORKOS_SECRET_")]
    assert "AGE_PASSPHRASE" not in os.environ
    assert words.encode() not in (tmp_path / "out.age").read_bytes()


def test_a_wrong_passphrase_leaves_no_file(plain: Path, tmp_path: Path) -> None:
    encrypt(
        plain, tmp_path / "out.age", Keys(passphrase=SecretValue("right " + os.urandom(4).hex()))
    )
    with pytest.raises(BackupError) as caught:
        decrypt(tmp_path / "out.age", tmp_path / "back", Keys(passphrase=SecretValue("wrong")))
    assert caught.value.code == "backup.wrong-passphrase"
    assert not (tmp_path / "back").exists()


@pytest.mark.parametrize("quantum", [False, True], ids=["x25519", "post-quantum"])
def test_public_keys_and_a_throwaway_key_of_the_same_kind(
    plain: Path, tmp_path: Path, seen: Seen, quantum: bool
) -> None:
    identity, public = age_key(tmp_path, quantum=quantum)
    made = encrypt(plain, tmp_path / "out.age", Keys(recipients=(public,)))
    assert made.passphrase is None
    assert made.recipients == ()
    assert made.throwaway is not None
    assert made.throwaway.reveal().startswith("AGE-SECRET-KEY-")
    assert kind(tmp_path / "out.age") == "keys"
    [keygen] = [
        command for command, _ in seen if command[1].startswith("-pq") and "-o" not in command
    ]
    assert keygen[1] == f"-pq={str(quantum).lower()}"
    [encrypting] = [command for command, _ in seen if "-e" in command]
    targets = encrypting[encrypting.index("-e") + 1 : -1]
    assert targets[:2] == ["-r", public]
    assert targets[2] == "-r"
    assert targets[3].startswith("age1pq1" if quantum else "age1")
    assert targets[3] != public
    decrypt(tmp_path / "out.age", tmp_path / "by-throwaway", made)  # From stdin: never on disk.
    decrypt(tmp_path / "out.age", tmp_path / "by-identity", Keys(identities=(identity,)))
    assert (
        (tmp_path / "by-throwaway").read_bytes() == (tmp_path / "by-identity").read_bytes() == PLAIN
    )
    secret = made.throwaway.reveal()
    assert not [arg for command, _ in seen for arg in command if secret in arg]
    if sys.platform != "win32":
        assert stat.S_IMODE((tmp_path / "out.age").stat().st_mode) == 0o600
        assert stat.S_IMODE((tmp_path / "by-identity").stat().st_mode) == 0o600


def test_a_key_that_doesnt_match_is_the_wrong_key(plain: Path, tmp_path: Path) -> None:
    _, public = age_key(tmp_path)
    (tmp_path / "other").mkdir()
    other, _ = age_key(tmp_path / "other")
    encrypt(plain, tmp_path / "out.age", Keys(recipients=(public,)))
    with pytest.raises(BackupError) as caught:
        decrypt(tmp_path / "out.age", tmp_path / "back", Keys(identities=(other,)))
    assert caught.value.code == "backup.wrong-key"
    assert not (tmp_path / "back").exists()


def test_a_bad_recipient_fails_encrypting_and_leaves_no_file(plain: Path, tmp_path: Path) -> None:
    with pytest.raises(BackupError) as caught:
        encrypt(plain, tmp_path / "out.age", Keys(recipients=("age1notakey",)))
    assert caught.value.code == "backup.age-failed"
    assert caught.value.what.startswith("age couldn't encrypt the backup: malformed recipient")
    assert not (tmp_path / "out.age").exists()


def test_a_file_age_cant_read_fails_decrypting(plain: Path, tmp_path: Path) -> None:
    identity, _ = age_key(tmp_path)
    with pytest.raises(BackupError) as caught:
        decrypt(plain, tmp_path / "back", Keys(identities=(identity,)))
    assert caught.value.code == "backup.age-failed"
    assert caught.value.what.startswith("age couldn't decrypt the backup: ")
    assert not (tmp_path / "back").exists()


def test_an_out_file_already_there_is_never_overwritten(plain: Path, tmp_path: Path) -> None:
    _, public = age_key(tmp_path)
    (tmp_path / "out.age").write_bytes(b"someone's file")
    with pytest.raises(FileExistsError):
        encrypt(plain, tmp_path / "out.age", Keys(recipients=(public,)))
    assert (tmp_path / "out.age").read_bytes() == b"someone's file"


@pytest.mark.parametrize("printed", [b"", b"# public key: age1abc\n", b"AGE-SECRET-KEY-1ABC\n"])
def test_age_keygen_that_prints_no_key_is_an_install_problem(
    plain: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, printed: bytes
) -> None:
    def keygen(command: list[str], *_: object) -> "subprocess.CompletedProcess[bytes]":
        return subprocess.CompletedProcess(command, 0, printed, b"")

    monkeypatch.setattr(encrypt_module, "run", keygen)
    with pytest.raises(BackupError) as caught:
        encrypt(plain, tmp_path / "out.age", Keys(recipients=("age1abc",)))
    assert (caught.value.what, caught.value.code) == (
        "age-keygen didn't print a key.",
        "backup.age-missing",
    )
    assert not (tmp_path / "out.age").exists()
