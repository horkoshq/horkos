"""secret_file.py: HORKOS_SECRET_<NAME>_FILE, owner-only, a regular file, small, UTF-8 text."""

import os
import sys
from pathlib import Path

import pytest

from horkos.secrets import SecretFileRefused, SecretValue
from horkos.secrets.keychain import MAX_BYTES
from horkos.secrets.secret_file import read_file
from tests.secrets.kit import assert_hidden, plain_secret

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="mode bits mean nothing on Windows")


def secret_file(tmp_path: Path, data: bytes, mode: int = 0o600) -> Path:
    path = tmp_path / "acme-key"
    path.write_bytes(data)
    path.chmod(mode)
    return path


@pytest.mark.parametrize("ending", [b"", b"\n", b"\r\n"])
def test_one_trailing_newline_is_stripped(tmp_path: Path, ending: bytes) -> None:
    value = plain_secret()
    path = secret_file(tmp_path, value.encode() + ending)
    assert read_file(str(path)) == SecretValue(value)


def test_everything_else_is_the_value(tmp_path: Path) -> None:
    path = secret_file(tmp_path, b"two\n\n")
    assert read_file(str(path)) == SecretValue("two\n")


@posix_only
@pytest.mark.parametrize("mode", [0o640, 0o604, 0o644, 0o444, 0o660, 0o602])
def test_group_or_other_access_is_refused_with_the_fix(tmp_path: Path, mode: int) -> None:
    value = plain_secret()
    path = secret_file(tmp_path, value.encode(), mode)
    with pytest.raises(SecretFileRefused) as caught:
        read_file(str(path))
    assert caught.value.what == (
        f"The secret file {path} can be read or written by others: its mode is {mode:04o}."
    )
    assert caught.value.fixes[0] == f"run chmod 600 {path}, so only its owner can read it."
    assert "defaultMode: 0400" in caught.value.fixes[1]
    assert_hidden(value, caught.value.what, *caught.value.fixes)


@posix_only
@pytest.mark.parametrize("mode", [0o600, 0o400])
def test_owner_only_is_read(tmp_path: Path, mode: int) -> None:
    path = secret_file(tmp_path, b"acme", mode)
    assert read_file(str(path)) == SecretValue("acme")


@posix_only
def test_a_symlink_is_judged_by_its_target(tmp_path: Path) -> None:
    # Kubernetes mounts each key as a symlink into a timestamped folder.
    target = secret_file(tmp_path, b"acme", 0o644)
    link = tmp_path / "link"
    link.symlink_to(target)
    with pytest.raises(SecretFileRefused, match="mode is 0644"):
        read_file(str(link))
    target.chmod(0o400)
    assert read_file(str(link)) == SecretValue("acme")


def test_a_folder_isnt_a_secret_file(tmp_path: Path) -> None:
    with pytest.raises(SecretFileRefused, match="isn't a regular file"):
        read_file(str(tmp_path))


@posix_only
def test_a_fifo_is_refused_without_waiting(tmp_path: Path) -> None:
    if sys.platform == "win32":  # pragma: no cover - skipped there; tells the type checker.
        return
    fifo = tmp_path / "fifo"
    os.mkfifo(fifo, 0o600)
    with pytest.raises(SecretFileRefused, match="isn't a regular file"):
        read_file(str(fifo))


def test_a_missing_file_says_so(tmp_path: Path) -> None:
    with pytest.raises(SecretFileRefused, match=r"Can't read the secret file .*missing"):
        read_file(str(tmp_path / "missing"))


@pytest.mark.parametrize(
    ("data", "said"),
    [
        (b"", "is empty"),
        (b"\n", "is empty"),
        (b"\xff\xfe", "isn't UTF-8 text"),
        (b"x" * (MAX_BYTES + 3), "is over 8 KiB"),
    ],
)
def test_empty_binary_and_large_files_are_refused(tmp_path: Path, data: bytes, said: str) -> None:
    with pytest.raises(SecretFileRefused, match=said):
        read_file(str(secret_file(tmp_path, data)))


def test_the_largest_file_is_read(tmp_path: Path) -> None:
    path = secret_file(tmp_path, b"x" * MAX_BYTES + b"\r\n")
    assert read_file(str(path)) == SecretValue("x" * MAX_BYTES)
