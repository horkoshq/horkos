"""Parse `.horkos/generated.txt` and check that every file listed there really is generated.

The format is UTF-8 text. Blank lines and lines starting with `#` are ignored. Every other line is
`<glob> | <command>`, split on the first ` | `. The glob is a repo-relative path (see
`horkos.checks.globs` for what `*`, `**` and `?` match), and the command is one bash command
line, run from the repository root. A file that matches any glob is exempt from the 500-line rule.
"""

import os
import signal
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from horkos.checks.files import ConfigError, run_git, tracked_files
from horkos.checks.globs import glob_matches

GENERATED_LIST = Path(".horkos") / "generated.txt"
SEPARATOR = " | "
DEFAULT_TIMEOUT_SECONDS = 300.0
OUTPUT_TAIL_LINES = 20


class GeneratedListError(ConfigError):
    """`.horkos/generated.txt` cannot be read or has a malformed line."""

    fix = (
        f"correct that line of {GENERATED_LIST.as_posix()}: each entry is "
        f"'<glob>{SEPARATOR}<command>', one glob per line."
    )


@dataclass(frozen=True, slots=True)
class Entry:
    """One line of the list: where it is, the glob, and the command that writes the files."""

    line: int
    glob: str
    command: str


def _parse_line(number: int, text: str) -> Entry:
    def error(reason: str) -> GeneratedListError:
        return GeneratedListError(f"{GENERATED_LIST.as_posix()}:{number}: {reason}")

    if SEPARATOR not in text:
        raise error(f"expected '<glob>{SEPARATOR}<command>'")
    glob, command = (part.strip() for part in text.split(SEPARATOR, 1))
    if not glob:
        raise error("the glob is empty")
    if not command:
        raise error("the command is empty")
    if glob.startswith("/"):
        raise error(f"the glob must be relative to the repository root: {glob}")
    if ".." in glob.split("/"):
        raise error(f"the glob must not contain '..': {glob}")
    return Entry(number, glob, command)


def parse_entries(text: str) -> list[Entry]:
    """Parse the text of the list. Raises `GeneratedListError` naming the line of any error."""
    entries: list[Entry] = []
    first_line: dict[str, int] = {}
    for number, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        entry = _parse_line(number, raw)
        if entry.glob in first_line:
            raise GeneratedListError(
                f"{GENERATED_LIST.as_posix()}:{number}: the glob {entry.glob} is already listed "
                f"on line {first_line[entry.glob]}"
            )
        first_line[entry.glob] = number
        entries.append(entry)
    return entries


def load_entries(root: Path) -> list[Entry]:
    """Read and parse the list in the repository at `root`. A missing list has no entries."""
    path = root / GENERATED_LIST
    if not path.exists():
        return []
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as error:
        raise GeneratedListError(f"{GENERATED_LIST.as_posix()} is not valid UTF-8") from error
    return parse_entries(text)


def is_exempt(path: str, entries: Sequence[Entry]) -> bool:
    """Return whether the repo-relative `path` matches any entry's glob."""
    return any(glob_matches(entry.glob, path) for entry in entries)


@dataclass(frozen=True, slots=True)
class EntryResult:
    """What happened when one entry was checked. `problem` is None when the entry passed."""

    entry: Entry
    problem: str | None = None
    changed: tuple[str, ...] = ()
    new: tuple[str, ...] = ()
    output: str = ""


def _status(root: Path) -> dict[str, str]:
    """Map each path git status reports to its two-letter status code."""
    items = run_git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    tokens = items.decode(errors="surrogateescape").split("\0")
    status: dict[str, str] = {}
    index = 0
    while index < len(tokens):
        token = tokens[index]
        index += 1
        if not token:
            continue
        code, path = token[:2], token[3:]
        status[path] = code
        if "R" in code or "C" in code:
            index += 1  # A rename or copy is followed by its source path.
    return status


def _run_command(root: Path, command: str, timeout: float) -> tuple[str | None, str]:
    """Run `command` with bash from `root`. Return the problem, if any, and the output's tail."""
    # The command is the repository's own trusted config, run by bash from PATH. It runs in its
    # own process group, so a timeout stops everything it started.
    process = subprocess.Popen(  # noqa: S603
        ["bash", "-c", command],  # noqa: S607
        cwd=root,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    try:
        raw, _ = process.communicate(timeout=timeout)
        problem = None if process.returncode == 0 else f"exited with code {process.returncode}"
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        raw, _ = process.communicate()
        problem = f"timed out after {timeout:g}s"
    tail = raw.decode(errors="replace").splitlines()[-OUTPUT_TAIL_LINES:]
    return problem, "\n".join(tail)


def check_entry(root: Path, entry: Entry, tracked: Sequence[str], timeout: float) -> EntryResult:
    """Rerun one entry's command and report any difference from what is committed.

    The command comes from the repository's own `.horkos/generated.txt`. It is trusted config,
    at the same level as the `justfile`: it runs unsandboxed, with bash, from the repository root.

    This never reverts or cleans anything. Files the command changed stay changed.
    """
    matched = [path for path in tracked if glob_matches(entry.glob, path)]
    if not matched:
        return EntryResult(entry, "stale entry: the glob matches no tracked file")
    before = _status(root)
    dirty = tuple(path for path in matched if path in before)
    if dirty:
        paths = ", ".join(dirty)
        return EntryResult(entry, f"uncommitted changes in {paths}; commit or restore them first")
    problem, output = _run_command(root, entry.command, timeout)
    after = _status(root)
    touched = sorted(
        path for path, code in after.items() if before.get(path) != code or path in matched
    )
    new = tuple(path for path in touched if after[path] == "??")
    changed = tuple(path for path in touched if after[path] != "??")
    if problem is None and touched:
        problem = "the command changed files: they differ from what is committed"
    return EntryResult(entry, problem, changed, new, output if problem else "")


def check_entries(root: Path, entries: Sequence[Entry], timeout: float) -> list[EntryResult]:
    """Check every entry, in order.

    The entries run one at a time on purpose: each one's change is found by comparing git status
    before and after its command, which only works when no other command runs at the same time.
    """
    tracked = tracked_files(root)
    return [check_entry(root, entry, tracked, timeout) for entry in entries]
