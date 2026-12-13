"""age.py: finding age 1.3 or later and its batchpass plugin, reading a file's age header, running
age with a scrubbed environment, and each of age's errors in Horkos's words with its own code."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from horkos.backups import age as age_module
from horkos.backups.age import HEADER, age_tool, batchpass, failure, kind, missing, run
from horkos.backups.errors import BackupError
from tests.backups.kit import age_or_skip


def where(name: str) -> str:
    """A stand-in for shutil.which that finds every program in /opt."""
    return f"/opt/{name}"


def said(version: bytes) -> object:
    """A stand-in for run that answers --version with `version`."""

    def fake(
        command: list[str], stdout: object, *_: object
    ) -> "subprocess.CompletedProcess[bytes]":
        return subprocess.CompletedProcess(command, 0, version, b"")

    return fake


def test_missing_says_how_to_install_age() -> None:
    error = missing("age isn't installed")
    assert error.what == "Encrypted backups need age 1.3 or later, and age isn't installed."
    assert error.fix.startswith(f"install age from {age_module.INSTALL}")
    assert error.code == "backup.age-missing"


def test_age_not_on_the_path_is_named(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(BackupError) as caught:
        age_tool()
    assert caught.value.what.endswith("and age isn't installed.")
    with pytest.raises(BackupError, match="age-keygen isn't installed"):
        age_tool("age-keygen")


def test_the_batchpass_plugin_not_on_the_path_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(BackupError) as caught:
        batchpass()
    assert "age-plugin-batchpass, which comes with it, isn't on the PATH" in caught.value.what
    assert caught.value.code == "backup.age-missing"


@pytest.mark.parametrize("version", [b"v1.2.1\n", b"v1.1.0-beta\n", b"(devel)\n"])
def test_an_age_older_than_1_3_is_refused_with_its_version(
    monkeypatch: pytest.MonkeyPatch, version: bytes
) -> None:
    monkeypatch.setattr(age_module.shutil, "which", where)
    monkeypatch.setattr(age_module, "run", said(version))
    with pytest.raises(BackupError) as caught:
        age_tool()
    assert caught.value.what.endswith(f"and age {version.decode().strip()} is too old.")


@pytest.mark.parametrize("version", [b"v1.3.0\n", b"v1.3.2\n", b"v2.0.0\n"])
def test_age_1_3_or_later_is_found(monkeypatch: pytest.MonkeyPatch, version: bytes) -> None:
    monkeypatch.setattr(age_module.shutil, "which", where)
    monkeypatch.setattr(age_module, "run", said(version))
    assert age_tool("age-keygen") == "/opt/age-keygen"


def test_the_installed_age_and_its_plugin_are_found() -> None:
    age_or_skip()
    assert Path(age_tool()).name.startswith("age")
    assert batchpass() == "batchpass"


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (HEADER + b"-> scrypt c2FsdA 18\nbody\n", "passphrase"),
        (HEADER + b"-> X25519 c29tZQ\nbody\n", "keys"),
        (HEADER + b"-> mlkem768x25519 c29tZQ\n", "keys"),
        (b"\x1f\x8b\x08\x00 a gzip archive", None),
        (b"age-encryption.org/v2\n-> scrypt x 18\n", None),
        (b"", None),
    ],
)
def test_the_header_says_how_a_file_is_encrypted(
    tmp_path: Path, data: bytes, expected: str | None
) -> None:
    path = tmp_path / "file"
    path.write_bytes(data)
    assert kind(path) == expected


def test_run_gives_age_no_horkos_secret_and_the_passphrase_only_in_its_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hidden = "pp-" + os.urandom(8).hex()
    monkeypatch.setenv("HORKOS_SECRET_ACME_KEY", os.urandom(8).hex())
    monkeypatch.setenv("ACME_PLAIN", "kept")
    script = "import json, os, sys; json.dump(dict(os.environ), sys.stdout)"
    done = run([sys.executable, "-c", script], None, {"AGE_PASSPHRASE": hidden})
    seen: dict[str, str] = json.loads(done.stdout)
    assert not [name for name in seen if name.upper().startswith("HORKOS_SECRET_")]
    assert seen["AGE_PASSPHRASE"] == hidden
    assert seen["ACME_PLAIN"] == "kept"
    assert "AGE_PASSPHRASE" not in os.environ
    assert done.returncode == 0
    assert done.stderr == b""


def test_run_feeds_stdin_and_never_raises_on_a_failure() -> None:
    script = "import sys; sys.stdout.write(sys.stdin.read().upper()); sys.exit(3)"
    done = run([sys.executable, "-c", script], None, stdin=b"abc")
    assert (done.returncode, done.stdout) == (3, b"ABC")
    nothing = run([sys.executable, "-c", "import sys; print(repr(sys.stdin.read()))"], None)
    assert nothing.stdout.strip() == b"''"


def test_run_writes_to_the_file_it_is_given(tmp_path: Path) -> None:
    with (tmp_path / "out").open("wb") as file:
        done = run([sys.executable, "-c", "print('into the file')"], file)
    assert done.stdout is None
    assert (tmp_path / "out").read_text().strip() == "into the file"


@pytest.mark.parametrize(
    ("stderr", "code", "what"),
    [
        (
            "age: error: incorrect passphrase\nage: report unexpected errors\n",
            "backup.wrong-passphrase",
            "The passphrase is wrong: the backup can't be decrypted with it.",
        ),
        (
            "age: error: no identity matched any of the recipients\n",
            "backup.wrong-key",
            "None of the keys given can decrypt this backup.",
        ),
        (
            'age: warning: x\nage: error: malformed recipient "age1x"\nage: report it\n',
            "backup.age-failed",
            'age couldn\'t encrypt the backup: malformed recipient "age1x"',
        ),
        ("  killed by a signal\n", "backup.age-failed", "age couldn't encrypt the backup: killed"),
        ("", "backup.age-failed", "age couldn't encrypt the backup: no reason given"),
    ],
)
def test_each_age_error_has_its_own_code(stderr: str, code: str, what: str) -> None:
    error = failure(stderr, "encrypt")
    assert error.code == code
    assert error.what.startswith(what)
    assert error.fix.endswith("Nothing was changed.")
