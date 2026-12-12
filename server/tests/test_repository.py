"""Rules about the repository itself, checked against git's index."""

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SYMLINK_MODE = "120000"


# The sdist ships the tests without the repository around them, so there is no index to read.
@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="not run from a git checkout")
def test_no_tracked_file_is_a_symlink() -> None:
    # Windows checkouts often turn a symlink into a small text file holding the target's path, so
    # the repository holds none. Copy the file instead, with a script listed in
    # .horkos/generated.txt, as scripts/copy-license-files.py does for server/LICENSE and NOTICE.
    staged = subprocess.run(
        ["git", "ls-files", "--stage", "-z"],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        check=True,
        timeout=60,
    ).stdout.decode(errors="surrogateescape")
    symlinks = [
        entry.split("\t", 1)[1]
        for entry in staged.split("\0")
        if entry and entry.split(" ", 1)[0] == SYMLINK_MODE
    ]
    assert symlinks == [], f"tracked symlinks (mode {SYMLINK_MODE}): {symlinks}"
