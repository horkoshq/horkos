"""Parse `.horkos/generated.txt` and check that every file listed there really is generated.

The format is UTF-8 text. Blank lines and lines starting with `#` are ignored. Every other line is
`<glob> | <command>`, split on the first ` | `. The glob is a repo-relative path (see
`horkos.checks.globs` for what `*`, `**` and `?` match). A file that matches any glob is exempt
from the 500-line rule.

The command is one program and its arguments, run without a shell, so it runs the same on Linux,
macOS and Windows. It is split into arguments with POSIX shell quoting rules (Python's `shlex`) on
every system, so paths in it use `/`. Shell operators and expansions (`&`, `|`, `;`, `<`, `>`,
`$` and backticks) are refused, because no shell would run them. The command runs from the
repository root, or from the directory a leading `in <directory>:` names, relative to the root:

    desktop/src-tauri/Cargo.lock | in desktop: cargo update --workspace
"""

import shlex
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from horkos.checks.files import ConfigError, run_git, tracked_files, without_bom
from horkos.checks.globs import glob_matches
from horkos.checks.process_tree import resolve_program, run_with_timeout

GENERATED_LIST = Path(".horkos") / "generated.txt"
SEPARATOR = " | "
DIRECTORY_KEYWORD = "in"
# Each is refused anywhere in a command, quoted or not: no shell runs the command to read them.
SHELL_OPERATORS = ("&", "|", ";", "<", ">", "$", "`")
DEFAULT_TIMEOUT_SECONDS = 300.0
OUTPUT_TAIL_LINES = 20


class GeneratedListError(ConfigError):
    """`.horkos/generated.txt` cannot be read or has a malformed line."""

    fix = (
        f"correct that line of {GENERATED_LIST.as_posix()}: each entry is "
        f"'<glob>{SEPARATOR}[{DIRECTORY_KEYWORD} <directory>:] <program> <argument>...', one glob "
        "per line, with no shell operators."
    )


@dataclass(frozen=True, slots=True)
class Command:
    """A command split into its program and arguments, and the directory it runs from."""

    argv: tuple[str, ...]
    directory: str = "."


@dataclass(frozen=True, slots=True)
class Entry:
    """One line of the list: where it is, the glob, and the command that writes the files.

    `command` is the text as written, which messages show. `parse_command` turns it into the
    program, its arguments and its directory.
    """

    line: int
    glob: str
    command: str


def _check_relative(kind: str, path: str) -> str | None:
    """Why `path` is not a plain repo-relative path with `/` separators, or None if it is."""
    parts = path.split("/")
    # A leading `/`, a backslash or a drive letter such as `C:` would leave the repository.
    if path.startswith("/") or "\\" in path or ":" in parts[0]:
        return f"the {kind} must be relative to the repository root, with '/': {path}"
    if ".." in parts:
        return f"the {kind} must not contain '..': {path}"
    return None


def parse_command(command: str) -> Command:
    """Split `command` into a `Command`. Raises `ValueError` with the reason it can't."""
    found = [operator for operator in SHELL_OPERATORS if operator in command]
    if found:
        hint = (
            f"; to run from a directory, start the command with '{DIRECTORY_KEYWORD} <directory>:'"
            if "&" in found
            else ""
        )
        raise ValueError(
            f"shell operators are not allowed: {' '.join(found)} (commands run without a "
            f"shell){hint}"
        )
    try:
        words = shlex.split(command)
    except ValueError as error:
        raise ValueError(f"the command can't be split into arguments: {error}") from error
    directory = "."
    if words and words[0] == DIRECTORY_KEYWORD:
        if len(words) < 3 or not words[1].endswith(":") or words[1] == ":":
            raise ValueError(f"expected '{DIRECTORY_KEYWORD} <directory>: <program> <argument>...'")
        directory = words[1].removesuffix(":")
        reason = _check_relative("directory", directory)
        if reason is not None:
            raise ValueError(reason)
        words = words[2:]
    if not words or not words[0]:
        raise ValueError("the command is empty")
    return Command(tuple(words), directory)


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
    reason = _check_relative("glob", glob)
    if reason is not None:
        raise error(reason)
    try:
        parse_command(command)
    except ValueError as problem:
        raise error(str(problem)) from problem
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
        text = without_bom(path.read_bytes()).decode("utf-8")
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
    """Run `command`, without a shell. Return the problem, if any, and the output's tail."""
    try:
        parsed = parse_command(command)
    except ValueError as error:
        return str(error), ""
    cwd = root / parsed.directory
    if not cwd.is_dir():
        return f"the directory {parsed.directory} does not exist", ""
    program = resolve_program(parsed.argv[0], cwd)
    if program is None:
        return f"{parsed.argv[0]} is not installed or not on PATH", ""
    try:
        finished = run_with_timeout([program, *parsed.argv[1:]], cwd, timeout)
    except OSError as error:
        return f"{parsed.argv[0]} could not start: {error.strerror or error}", ""
    if finished.returncode is None:
        problem: str | None = f"timed out after {timeout:g}s"
    elif finished.returncode != 0:
        problem = f"exited with code {finished.returncode}"
    else:
        problem = None
    tail = finished.output.decode(errors="replace").splitlines()[-OUTPUT_TAIL_LINES:]
    return problem, "\n".join(tail)


def check_entry(root: Path, entry: Entry, tracked: Sequence[str], timeout: float) -> EntryResult:
    """Rerun one entry's command and report any difference from what is committed.

    The command comes from the repository's own `.horkos/generated.txt`. It is trusted config,
    at the same level as the `justfile`: it runs unsandboxed, without a shell, from the repository
    root or the directory its entry names.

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
