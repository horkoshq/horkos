"""A Claude Code PreToolUse hook that refuses a Write or Edit leaving a file over the limit.

Claude Code runs `horkos hooks line-cap` before every `Write` and `Edit` call, as set up in
`.claude/settings.json`, and passes the call as JSON on standard input. The hook works out what
the file would hold after the call and:

- denies the call when the file would be over `MAX_LINES` and longer than it is now (a new file
  counts as 0 lines now);
- allows it, with a note for Claude, when a file already over the limit stays the same or shrinks;
- allows it silently otherwise.

Files exempt in `.horkos/generated.txt`, files git ignores, binary content and files outside
this project pass. This is the third layer of the 500-line rule, after the pre-commit hook and CI,
which remain the gate: it only gives Claude feedback before a file is written.

Known gap: files written through shell commands, such as a heredoc, `sed -i` or a generator, never
reach this hook. The pre-commit hook and CI catch them.

The hook never fails closed. A malformed payload, a malformed `.horkos/generated.txt`, a git
error or a file it cannot read lets the call through, with one note on standard error. It always
exits 0 and prints its decision as JSON, the form the Claude Code hooks reference describes for
structured control. It reads only the payload, the file, the generated-file list and git's ignore
rules.

The settings run it in shell form, ending in `|| exit 1`, because Claude Code treats exit code 2
as a refusal, and `uv` and Typer exit 2 on their own errors (a build failure, or a checkout that
has no `hooks` command). Exit code 1 is a non-blocking error, and `"onFailure": "continue"` keeps
it non-blocking on Windows without Git Bash too.
"""

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, cast

from horkos.checks.files import CheckError, is_ignored, repo_root, run_git
from horkos.checks.generated import GENERATED_LIST, is_exempt, load_entries
from horkos.checks.lines import MAX_LINES, count_lines, is_binary
from horkos.output import clean

WRITE = "Write"
EDIT = "Edit"

SPLIT_ADVICE = (
    "Split it along a responsibility boundary (a module, a test group, a scenario with its "
    "fixtures), never a part1/part2 cut. Only files listed in "
    f"`{GENERATED_LIST.as_posix()}` with the command that writes them are exempt."
)


@dataclass(frozen=True, slots=True)
class Decision:
    """What the hook prints to standard output and standard error, and its exit code."""

    stdout: str = ""
    stderr: str = ""
    exit_code: int = 0


ALLOW = Decision()


class SkipError(Exception):
    """The hook cannot judge this call, so the call passes with this note."""


@dataclass(frozen=True, slots=True)
class Call:
    """A Write or Edit call: the tool, the absolute file path and the tool's input fields."""

    tool: str
    path: Path
    fields: dict[str, object]


def _object(value: object, what: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise SkipError(f"{what} is not a JSON object")
    return cast("dict[str, object]", value)


def _string(fields: dict[str, object], key: str) -> str:
    value = fields.get(key)
    if not isinstance(value, str):
        raise SkipError(f"tool_input.{key} is missing or not a string")
    return value


def parse_payload(payload_text: str) -> Call:
    """Parse the hook payload. Raises `SkipError` when it is not a Write or Edit call."""
    try:
        payload = _object(json.loads(payload_text), "the payload")
    except json.JSONDecodeError as error:
        raise SkipError(f"the payload is not valid JSON: {error}") from error
    tool = payload.get("tool_name")
    if tool not in (WRITE, EDIT):
        raise SkipError(f"unexpected tool_name {tool!r}; only Write and Edit are checked")
    fields = _object(payload.get("tool_input"), "tool_input")
    path = Path(_string(fields, "file_path"))
    if not path.is_absolute():
        raise SkipError(f"tool_input.file_path is not absolute: {path}")
    if tool == WRITE:
        _string(fields, "content")
    else:
        _string(fields, "old_string")
        _string(fields, "new_string")
        if not isinstance(fields.get("replace_all", False), bool):
            raise SkipError("tool_input.replace_all is not a boolean")
    return Call(tool, path, fields)


def apply_edit(text: str, old: str, new: str, replace_all: bool) -> str | None:
    """Replace `old` with `new` literally, as the Edit tool does, or return None if it can't.

    Without `replace_all`, `old` must occur exactly once. No regular expressions are involved, so
    `$1` or `\\1` in `new` is inserted as written.
    """
    occurrences = text.count(old)
    if occurrences == 0 or (old == "" and text != ""):
        return None
    if replace_all:
        return text.replace(old, new)
    if occurrences != 1:
        return None
    return text.replace(old, new, 1)


def verdict(path: str, before: int, after: int) -> Decision:
    """Decide on a call that takes the file at `path` from `before` lines to `after` lines."""
    if after <= MAX_LINES:
        return ALLOW
    if after > before:
        reason = f"{path} would be {after} lines, over the {MAX_LINES}-line limit. {SPLIT_ADVICE}"
        return _output({"permissionDecision": "deny", "permissionDecisionReason": reason})
    context = (
        f"{path} is {after} lines, still over the {MAX_LINES}-line limit. The change does not "
        f"grow it, so it was allowed, but the file should be split. {SPLIT_ADVICE}"
    )
    return _output({"additionalContext": context})


def _output(fields: dict[str, str]) -> Decision:
    output = {"hookSpecificOutput": {"hookEventName": "PreToolUse", **fields}}
    return Decision(stdout=json.dumps(output))


def _note(problem: str) -> Decision:
    # The problem can quote the payload or a file name, so control characters are removed.
    return Decision(
        stderr=f"line-cap hook: {clean(problem)}. The call passes unchecked; the pre-commit hook "
        f"and CI remain the gate."
    )


def _common_dir(root: Path) -> Path:
    output = run_git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(output.decode().strip()).resolve()


def _in_project(project: Path, root: Path) -> bool:
    """Whether `root` is the project's repository or one of its worktrees."""
    return root == project or _common_dir(root) == _common_dir(project)


def _nearest_dir(path: Path) -> Path | None:
    # Write creates missing parent directories, so start git from the nearest one that exists.
    # On Windows none may exist: a drive that isn't there (Z:\\) or a share that can't be reached.
    return next((candidate for candidate in path.parents if candidate.is_dir()), None)


def _content_after(call: Call, current: bytes) -> bytes | None:
    if call.tool == WRITE:
        return _string(call.fields, "content").encode()
    try:
        text = current.decode()
    except UnicodeDecodeError as error:
        raise SkipError(f"{call.path} is not valid UTF-8") from error
    replace_all = call.fields.get("replace_all", False) is True
    old, new = _string(call.fields, "old_string"), _string(call.fields, "new_string")
    after = apply_edit(text, old, new, replace_all)
    return None if after is None else after.encode()


def _decide(payload_text: str, project_dir: Path) -> Decision:
    call = parse_payload(payload_text)
    project = repo_root(project_dir)
    nearest = _nearest_dir(call.path)
    if nearest is None:
        return ALLOW  # No folder of the path exists, so no repository holds it.
    try:
        root = repo_root(nearest)
    except CheckError:
        return ALLOW  # Outside any git repository.
    if not _in_project(project, root):
        return ALLOW
    try:
        relative = call.path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return ALLOW  # A symlink that leads out of the repository.
    if is_exempt(relative, load_entries(root)) or is_ignored(root, relative):
        return ALLOW
    current = call.path.read_bytes() if call.path.exists() else b""
    after = _content_after(call, current)
    if after is None or is_binary(after):
        return ALLOW  # The Edit tool refuses an edit that does not apply.
    return verdict(relative, count_lines(current), count_lines(after))


def decide(payload_text: str, project_dir: Path) -> Decision:
    """Decide on the call in `payload_text` for the project whose checkout holds `project_dir`."""
    try:
        return _decide(payload_text, project_dir)
    except SkipError as error:
        return _note(str(error))
    except CheckError as error:
        return _note(str(error))
    except OSError as error:
        return _note(f"cannot read the file: {error}")
    except subprocess.TimeoutExpired:
        return _note("git timed out")


def run(stdin: BinaryIO, project_dir: Path) -> Decision:
    """Read the payload from `stdin` as UTF-8 and decide on it."""
    return decide(stdin.read().decode(errors="replace"), project_dir)
