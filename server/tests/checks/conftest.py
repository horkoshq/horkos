"""A throwaway git repository for the check tests, isolated from the user's git config.

Test modules import `Repo` only for type checking, because pytest's importlib mode does not put
this directory on the import path.
"""

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest


class Repo:
    """A git repository in a temporary directory, with helpers to write files and commit."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def git(self, *args: str) -> str:
        completed = subprocess.run(  # noqa: S603
            ["git", *args],  # noqa: S607
            cwd=self.root,
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        return completed.stdout

    def write(self, path: str, content: str | bytes) -> Path:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_bytes(content.encode())
        return target

    def symlink(self, link: str, target: str | Path) -> None:
        """Make `link` point at `target`, or skip the test where symlinks can't be made.

        Windows allows them only with Developer Mode or an elevated shell (error 1314 otherwise).
        """
        try:
            (self.root / link).symlink_to(target)
        except OSError as error:
            if getattr(error, "winerror", None) == 1314:  # ERROR_PRIVILEGE_NOT_HELD
                pytest.skip("this Windows account can't create symlinks")
            raise

    def commit(self) -> None:
        self.git("add", "--all")
        self.git("commit", "--quiet", "--no-verify", "--allow-empty", "--message", "test")

    @staticmethod
    def lines_of(count: int) -> str:
        """Return text with exactly `count` lines, each ending in a newline."""
        return "".join(f"line {number}\n" for number in range(count))

    def status(self) -> str:
        return self.git("status", "--porcelain", "--untracked-files=all")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Repo:
    """Create a git repository with one commit, and make it the current directory."""
    # A git hook or the user's environment can point git elsewhere. Clear all of that.
    for name in list(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    root = tmp_path / "repo"
    root.mkdir()
    repo = Repo(root)
    repo.git("init", "--quiet", "--initial-branch=main")
    repo.git("config", "user.name", "Test User")
    repo.git("config", "user.email", "test@example.com")
    repo.git("config", "commit.gpgsign", "false")
    repo.write("README.md", "hello\n")
    repo.commit()
    monkeypatch.chdir(root)
    return repo


@pytest.fixture
def gen_tool() -> str:
    """The command that runs tests/checks/fixtures/gen_tool.py, quoted for a generated.txt line.

    Absolute paths are quoted, so a Windows path keeps its backslashes when the line is split.
    """
    script = Path(__file__).resolve().parent / "fixtures" / "gen_tool.py"
    return f"{shlex.quote(sys.executable)} {shlex.quote(str(script))}"
