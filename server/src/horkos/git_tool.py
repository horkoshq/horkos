"""find_git: the one way Horkos finds the git program, shared by the sample repo and horkos.repos.

It finds git on PATH, runs Git for Windows' real git.exe rather than its launcher, and checks the
version once per process. Each caller runs git its own way: the sample repo isolated from every
config (horkos.sample.git), the repositories in horkos.yaml read-only with the user's config
(horkos.repos.git).

Sources, checked 14 Dec 2026 against git 2.56:
- SSH signing, which the sample repo needs, arrived in git 2.34.0:
  Documentation/RelNotes/2.34.0.adoc in https://github.com/git/git
- git rev-parse --path-format, which horkos.repos uses, arrived in git 2.31.0:
  Documentation/RelNotes/2.31.0.adoc in https://github.com/git/git
"""

import re
import shutil
import subprocess
from functools import cache
from pathlib import Path

from horkos.secrets import child_environment

MINIMUM_GIT = (2, 34, 0)
"""The oldest git Horkos runs: the sample repo signs commits with SSH keys (gpg.format=ssh)."""

INSTALL_GIT = (
    "Linux: install git 2.34 or later from your distribution, such as: sudo apt install git",
    "macOS: brew install git, or xcode-select --install",
    "Windows: winget install --id Git.Git",
)


class GitToolError(Exception):
    """git is missing or too old. `fix` holds one line per way to install it."""

    def __init__(self, what: str, fix: tuple[str, ...] = INSTALL_GIT) -> None:
        super().__init__(what)
        self.what = what
        self.fix = fix


def parse_version(text: str) -> tuple[int, int, int]:
    """The version in `git --version` output: `git version 2.47.1.windows.1` is (2, 47, 1)."""
    found = re.match(r"git version (\d+)\.(\d+)(?:\.(\d+))?", text.strip())
    if found is None:
        raise GitToolError(f"can't read the git version from {text.strip()!r}")
    major, minor, patch = found.groups(default="0")
    return int(major), int(minor), int(patch)


def check_version(text: str) -> None:
    """Raise GitToolError if the `git --version` output names a git older than MINIMUM_GIT."""
    version = parse_version(text)
    if version < MINIMUM_GIT:
        have = ".".join(map(str, version))
        need = ".".join(map(str, MINIMUM_GIT[:2]))
        raise GitToolError(f"git {have} is too old: Horkos needs git {need} or later")


LAUNCHED_GIT_FOLDERS = ("mingw64", "clangarm64", "mingw32")
"""Where Git for Windows keeps the real git.exe, for x64, arm64 and 32-bit installs."""


def skip_launcher(program: str) -> str:
    """The git that `program` starts, when it is Git for Windows' launcher; else `program`.

    On Windows, the git on PATH is usually the launcher in Git\\cmd or Git\\bin, which starts
    Git\\mingw64\\bin\\git.exe: two processes for every command, and starting a process is
    slow on Windows. Running the real one directly halves that. It finds its DLLs beside it.
    """
    git_root = Path(program).resolve().parent.parent
    for folder in LAUNCHED_GIT_FOLDERS:
        real = git_root / folder / "bin" / Path(program).name
        if real.is_file():
            return str(real)
    return program


@cache
def find_git() -> str:
    """The git program's full path, checked once to be new enough. Raises GitToolError."""
    found = shutil.which("git")
    if found is None:
        raise GitToolError("git is not installed, or not on PATH")
    program = skip_launcher(found)
    result = subprocess.run(  # noqa: S603  A list of arguments, no shell.
        [program, "--version"],
        env=child_environment(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    check_version(result.stdout)
    return program
