"""Reads a role file that horkos.yaml names, by the loader's safe path rules.

The file must be inside the folder that holds horkos.yaml, even through a link, as the loader
checks, because a role file is read into an agent's instructions. It's read as UTF-8, with or
without a byte order mark, at most MAX_ROLE_FILE_BYTES long, and its line endings read as LF so
lines and columns match an editor's on every system.
"""

from dataclasses import dataclass
from pathlib import Path, PurePath

from horkos.config import (
    MAX_ROLE_FILE_BYTES,
    ConfigProblem,
    LoadedConfig,
    Source,
    file_problem,
    resolve_relative_file,
)

_BYTE_ORDER_MARK = b"\xef\xbb\xbf"


@dataclass(frozen=True)
class RoleText:
    """A role file's text, or the problem that kept it from being read, and the file as
    problems name it."""

    role: str
    """The role file as horkos.yaml writes it, such as roles/reviewer.md."""
    shown_as: PurePath
    text: str
    """The text with LF line endings, or "" when it couldn't be read."""
    problem: ConfigProblem | None


def shown(file: Path, cwd: Path) -> PurePath:
    """The file as problems name it: from `cwd` when it's inside it, else in full."""
    return file.relative_to(cwd) if file.is_relative_to(cwd) else file


def read_role(loaded: LoadedConfig, role: str, cwd: Path) -> RoleText:
    """The role file `role`, which horkos.yaml names, read from the folder that holds it."""
    file = resolve_relative_file(role, folder=loaded.folder)
    shown_as = shown(file, cwd)
    found = file_problem(role, loaded.folder)
    if found is not None:
        message = f"{role} isn't a file inside {loaded.folder}."
        fix = "Run horkos config validate, which says what's wrong with it."
        return _failed(role, shown_as, message, fix, "role_file_unusable")
    try:
        with file.open("rb") as stream:
            raw = stream.read(MAX_ROLE_FILE_BYTES + 1)
    except OSError as error:
        message = f"{shown_as} can't be read: {error.strerror or error}."
        return _failed(role, shown_as, message, "Check that you can read it.", "file_unreadable")
    if len(raw) > MAX_ROLE_FILE_BYTES:
        message = f"{shown_as} is larger than {MAX_ROLE_FILE_BYTES // 1024} KiB."
        return _failed(role, shown_as, message, "Make it shorter.", "file_too_large")
    try:
        text = raw.removeprefix(_BYTE_ORDER_MARK).decode("utf-8")
    except UnicodeDecodeError:
        message = f"{shown_as} isn't UTF-8 text."
        return _failed(role, shown_as, message, "Save it as UTF-8.", "not_utf8")
    return RoleText(role, shown_as, text.replace("\r\n", "\n").replace("\r", "\n"), None)


def _failed(role: str, shown_as: PurePath, message: str, fix: str, code: str) -> RoleText:
    source = Source.file(shown_as, 1, 1)
    return RoleText(role, shown_as, "", ConfigProblem(None, source, message, fix, code))
