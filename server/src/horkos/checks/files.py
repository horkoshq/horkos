"""Find the repository root and the files to check, by asking git.

Git always runs with a list of arguments, never through a shell.
"""

import os
import subprocess
from collections.abc import Iterable, Sequence
from pathlib import Path, PurePosixPath

from horkos.output.exit_codes import ExitCode
from horkos.secrets import child_environment

GIT_TIMEOUT_SECONDS = 60
UTF8_BOM = b"\xef\xbb\xbf"
READ_FIX = (
    "check that the file exists and that no other program holds it open, then run the check again."
)


class CheckError(Exception):
    """A problem that stops a check from running at all, such as not being in a git repository.

    It carries the exit code the command ends with and the `fix:` line it prints. A plain
    `CheckError` is the environment's: git missing, a tool that fails or times out. It exits 1.
    """

    exit_code: ExitCode = ExitCode.FAILED
    fix: str = "correct the problem above, then run the check again."
    code: str
    """Its code in horkos.errors: fixed by each subclass, given where the base class is raised."""

    def __init__(self, message: str, fix: str | None = None, *, code: str | None = None) -> None:
        super().__init__(message)
        if fix is not None:
            self.fix = fix
        if code is not None:
            self.code = code


class ConfigError(CheckError):
    """A config, policy or manifest file that is missing or malformed. It exits 3."""

    exit_code = ExitCode.CONFIG
    code = "check.bad-config"


class UsageError(CheckError):
    """An argument the check can't use, such as a path outside the repository. It exits 2."""

    exit_code = ExitCode.USAGE
    code = "check.bad-argument"


def without_bom(data: bytes) -> bytes:
    """`data` without a leading UTF-8 byte order mark.

    Windows PowerShell 5.1 (`Set-Content -Encoding UTF8`) and older Notepad start UTF-8 files
    with one. Decoded, it stays at the start of the first line, where it breaks a TOML key or
    hides a list's first entry, so every file the checks read as config drops it first.
    """
    return data.removeprefix(UTF8_BOM)


def read_file(path: Path, shown: str) -> bytes:
    """The bytes of `path`. Raises `CheckError` naming `shown` if it can't be read.

    On Windows a file another program holds open can refuse to be read (a sharing violation),
    and on any system a file can vanish between git listing it and the check reading it.
    """
    try:
        return path.read_bytes()
    except OSError as error:
        raise CheckError(
            f"can't read {shown}: {error.strerror or error}", READ_FIX, code="check.cant-read"
        ) from error


def _git(cwd: Path, args: Sequence[str]) -> subprocess.CompletedProcess[bytes]:
    # A fixed program with a list of arguments, found on PATH like every other tool.
    try:
        return subprocess.run(  # noqa: S603
            ["git", *args],  # noqa: S607
            cwd=cwd,
            env=child_environment(),
            capture_output=True,
            check=False,
            timeout=GIT_TIMEOUT_SECONDS,
        )
    except FileNotFoundError as error:
        raise CheckError(
            "git is not installed or not on PATH",
            "install git, then run the check again.",
            code="check.git-missing",
        ) from error


def _failed(args: Sequence[str], completed: subprocess.CompletedProcess[bytes]) -> CheckError:
    message = completed.stderr.decode(errors="replace").strip()
    return CheckError(f"git {' '.join(args)} failed: {message}", code="check.git-failed")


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
        # Any other failure keeps git's own message, such as Git for Windows refusing a repository
        # owned by another account ("detected dubious ownership"), which needs another fix.
        if "not a git repository" not in str(error):
            raise
        raise CheckError(
            f"not inside a git repository: {start}",
            "run the check from inside a git checkout of the project.",
            code="check.not-a-repository",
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


def _with_folders(paths: Iterable[str]) -> set[str]:
    known: set[str] = set()
    for path in paths:
        known.add(path)
        known.update(parent.as_posix() for parent in PurePosixPath(path).parents)
    known.discard(".")
    return known


def _listed(root: Path) -> list[str]:
    # Tracked files and the untracked files that are not ignored: what the checks look at.
    return _split_z(run_git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"))


def git_spelling(root: Path, relative: str, known: Iterable[str]) -> str:
    """Return the repo-relative `relative` spelled as git spells it, as the file system matches it.

    `known` holds git's paths. The file systems macOS and Windows use by default ignore case, so
    `Design` there opens design/, while git keeps each path in its own case. A path that exists
    under another case is the one in `known` that is the same file. Where case matters, as on
    Linux, `Design` is a different path, so it is kept as typed, and matches nothing.
    """
    folders = _with_folders(known)
    target = root / relative
    if relative in ("", ".") or relative in folders or not target.exists():
        return relative
    folded = relative.casefold()
    for candidate in sorted(folders):
        if candidate.casefold() == folded and _same_file(root / candidate, target):
            return candidate
    return relative


def _same_file(one: Path, other: Path) -> bool:
    # A tracked file deleted from the working tree is in git's list but not on disk.
    try:
        return os.path.samefile(one, other)
    except OSError:
        return False


def repo_paths(root: Path, given: Sequence[str]) -> list[str]:
    """Each path in `given`, resolved against `root` and spelled as git spells it."""
    relative = [relative_path(root, path) for path in given]
    if not any(path not in ("", ".") and (root / path).exists() for path in relative):
        return relative
    known = _listed(root)
    return [git_spelling(root, path, known) for path in relative]


def list_files(root: Path, paths: Sequence[str] = ()) -> list[str]:
    """Return the repo-relative paths of the regular files to check, sorted.

    With no `paths`, these are the tracked files plus the untracked files that are not ignored, so a
    new file is caught before it is staged. With `paths`, only those, resolved against `root` and
    spelled as git spells them (see `git_spelling`). Symlinks, directories and files that no longer
    exist are skipped.
    """
    candidates = set(repo_paths(root, paths)) if paths else set(_listed(root))
    return sorted(path for path in candidates if _is_checkable(root / path))
