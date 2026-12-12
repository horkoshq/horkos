"""The published test key: signing with it, and trusting it in the sample repo only."""

import os
import stat
import subprocess
from importlib.resources import files
from pathlib import Path

import pytest

from horkos.sample import SampleError
from horkos.sample import signing as signing_module
from horkos.sample.git import find_git
from horkos.sample.signing import (
    INSTALL_SSH_KEYGEN,
    PRINCIPAL,
    PUBLIC_KEY,
    allowed_signers,
    find_ssh_keygen,
    install_key,
    signing_config,
)
from tests.sample.test_git import nowhere

ROOT = Path(__file__).resolve().parents[3]
DATA = files("horkos.sample") / "data"
KEY_COMMENT = "horkos sample repo test key, do not trust"
# Where the public key may appear: the sample package, which holds the key and writes the
# allowed signers file into each sample repo, and the tests.
ALLOWED_PLACES = ("server/src/horkos/sample/", "server/tests/")


def test_the_key_says_it_is_not_to_be_trusted() -> None:
    assert PUBLIC_KEY.startswith("ssh-ed25519 ")
    assert PUBLIC_KEY.endswith(KEY_COMMENT)
    first_line = (DATA / "README.md").read_text(encoding="utf-8").splitlines()[0]
    assert "test key" in first_line
    assert "never trust it" in first_line


def test_allowed_signers_trust_sam_for_git_signatures_only() -> None:
    assert allowed_signers() == f'{PRINCIPAL} namespaces="git" {PUBLIC_KEY}\n'
    assert PRINCIPAL == "sam@acme.example"


def test_the_installed_key_is_the_private_half_readable_by_its_owner_only(tmp_path: Path) -> None:
    key = install_key(tmp_path)
    ssh_keygen = find_ssh_keygen(find_git())
    derived = subprocess.run(  # noqa: S603  A list of arguments, no shell.
        [ssh_keygen, "-y", "-f", str(key)], capture_output=True, text=True, check=True, timeout=60
    )
    assert derived.stdout.split()[:2] == PUBLIC_KEY.split()[:2]
    if os.name != "nt":  # Windows has no mode bits: ssh-keygen checks the access list there.
        assert stat.S_IMODE(key.stat().st_mode) == 0o600


def test_signing_config_names_the_key_and_the_program(tmp_path: Path) -> None:
    config = signing_config(tmp_path / "key", "/bin/ssh-keygen")
    assert config == {
        "gpg.format": "ssh",
        "user.signingKey": str(tmp_path / "key"),
        "gpg.ssh.program": "/bin/ssh-keygen",
    }


def test_find_ssh_keygen_prefers_the_one_bundled_with_git(tmp_path: Path) -> None:
    # Git for Windows' layout: cmd\git.exe, and usr\bin\ssh-keygen.exe beside it.
    name = "ssh-keygen.exe" if os.name == "nt" else "ssh-keygen"
    bundled = tmp_path / "Git" / "usr" / "bin" / name
    bundled.parent.mkdir(parents=True)
    bundled.write_bytes(b"")
    bundled.chmod(0o755)
    found = find_ssh_keygen(str(tmp_path / "Git" / "cmd" / "git"))
    assert Path(found).resolve() == bundled.resolve()


def test_find_ssh_keygen_explains_a_missing_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(signing_module.shutil, "which", nowhere)
    with pytest.raises(SampleError, match="ssh-keygen is not installed") as caught:
        find_ssh_keygen("/usr/bin/git")
    assert caught.value.fix == INSTALL_SSH_KEYGEN


@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="not run from a git checkout")
def test_no_allowed_signers_file_outside_the_sample_trusts_the_key() -> None:
    key_body = PUBLIC_KEY.split()[1].encode()
    tracked = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        check=True,
        timeout=60,
    ).stdout.decode()
    holding = [
        path
        for path in tracked.split("\0")
        if path and (ROOT / path).is_file() and key_body in (ROOT / path).read_bytes()
    ]
    assert holding, "the public key should be found in the sample package at least"
    assert [path for path in holding if not path.startswith(ALLOWED_PLACES)] == []
