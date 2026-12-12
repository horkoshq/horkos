"""Find the repository root and the files to check, by asking git.

Git always runs with a list of arguments, never through a shell.
"""

import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

from horkos.output.exit_codes import ExitCode

GIT_TIMEOUT_SECONDS = 60


class CheckError(Exception):
    """A problem that stops a check from running at all, such as not being in a git repository.

    It carries the exit code the command ends with and the `fix:` line it prints. A plain
    `CheckError` is the environment's: git missing, a tool that fails or times out. It exits 1.
    """

    exit_code: ExitCode = ExitCode.FAILED
    fix: str = "correct the problem above, then run the check again."

    def __init__(self, message: str, fix: str | None = None) -> None:
        super().__init__(message)
        if fix is not None:
            self.fix = fix


class ConfigError(CheckError):
    """A config, policy or manifest file that is missing or malformed. It exits 3."""

    exit_code = ExitCode.CONFIG


class UsageError(CheckError):
    """An argument the check can't use, such as a path outside the repository. It exits 2."""

    exit_code = ExitCode.USAGE


def _git(cwd: Path, args: Sequence[str]) -> subprocess.CompletedProcess[bytes]:
    # A fixed program with a list of arguments, found on PATH like every other tool.
    try:
        return subprocess.run(  # noqa: S603
            ["git", *args],  # noqa: S607
            cwd=cwd,
            capture_output=True,
            check=False,
            timeout=GIT_TIMEOUT_SECONDS,
        )
    except FileNotFoundError as error:
        raise CheckError(
            "git is not installed or not on PATH", "install git, then run the check again."
        ) from error


def _failed(args: Sequence[str], completed: subprocess.CompletedProcess[bytes]) -> CheckError:
    message = completed.stderr.decode(errors="replace").strip()
    return CheckError(f"git {' '.join(args)} failed: {message}")


def run_git(cwd: Path, *args: str) -> bytes:
    """Run `git` with `args` in `cwd` and return its standard output."""
    completed = _git(cwd, args)
    if completed.returncode != 0:
        raise _failed(args, completed)
    return completed.stdout


def is_ignored(root: Path, path: str) -> bool:
    """Return whether git ignores the repo-relative `path`, which need not exist.

    A tracked file is never ignored, as `git check-ignore` reports it.
    """
    args = ("check-ignore", "--quiet", "--", path)
    completed = _git(root, args)
    # check-ignore exits 0 when the path is ignored, 1 when it is not, and 128 on an error.
    if completed.returncode not in (0, 1):
        raise _failed(args, completed)
    return completed.returncode == 0


def repo_root(cwd: Path | None = None) -> Path:
    """Return the root of the git repository that contains `cwd` (by default the current one)."""
    start = cwd if cwd is not None else Path.cwd()
    try:
        output = run_git(start, "rev-parse", "--show-toplevel")
    except CheckError as error:
        raise CheckError(
            f"not inside a git repository: {start}",
            "run the check from inside a git checkout of the project.",
        ) from error
    return Path(output.decode().strip())


def _split_z(output: bytes) -> list[str]:
    return [item for item in output.decode(errors="surrogateescape").split("\0") if item]


def tracked_files(root: Path) -> list[str]:
    """Return every path in git's index, repo-relative, sorted."""
    return sorted(_split_z(run_git(root, "ls-files", "-z", "--cached")))


def _is_checkable(path: Path) -> bool:
    # Symlinks point at files that are checked in their own right. Deleted files no longer exist.
    return not path.is_symlink() and path.is_file()


def relative_path(root: Path, given: str) -> str:
    """Return `given`, resolved against `root`, as a repo-relative path with `/` separators."""
    absolute = Path(os.path.normpath(root / given))
    try:
        return absolute.relative_to(root).as_posix()
    except ValueError as error:
        raise UsageError(
            f"path is outside the repository: {given}",
            "give paths inside the repository, relative to its root.",
        ) from error


def list_files(root: Path, paths: Sequence[str] = ()) -> list[str]:
    """Return the repo-relative paths of the regular files to check, sorted.

    With no `paths`, these are the tracked files plus the untracked files that are not ignored, so a
    new file is caught before it is staged. With `paths`, only those, resolved against `root`.
    Symlinks, directories and files that no longer exist are skipped.
    """
    if paths:
        candidates = {relative_path(root, given) for given in paths}
    else:
        output = run_git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
        candidates = set(_split_z(output))
    return sorted(path for path in candidates if _is_checkable(root / path))
