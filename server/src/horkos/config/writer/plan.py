"""plan_change(): a change made in memory and checked, with what it does to each file. Nothing
is written: apply_plan() writes a plan that's ok."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePath

from horkos.config.document import ConfigDocument, EditError, preview
from horkos.config.loader import ConfigLoadError, ConfigProblem, load_config
from horkos.config.writer.editing import make_edit
from horkos.config.writer.edits import Edit, WriteRoleFile
from horkos.config.writer.file_change import FileChange
from horkos.config.writer.fingerprint import fingerprint
from horkos.config.writer.role_files import role_file_change

_VERBS = {"set_value": "set", "delete_key": "delete", "rename_key": "rename", "move_key": "move"}


@dataclass(frozen=True)
class Plan:
    """A change, made in memory and checked: each file it touches, and the problems, if any."""

    config_file: Path
    edits: tuple[Edit, ...]
    files: tuple[FileChange, ...]
    """horkos.yaml first, changed or not, then each role file written, in the edits' order."""
    problems: tuple[ConfigProblem, ...]
    """What stops the change: an edit that can't be made, or the loader's problems with the
    result, unchanged."""

    @property
    def ok(self) -> bool:
        """Whether the change can be applied: every edit was made and the result is valid."""
        return not self.problems

    @property
    def unchanged(self) -> bool:
        """Whether every file would stay as it is, so applying the plan writes nothing."""
        return not any(change.changed for change in self.files)

    @property
    def diff(self) -> str:
        """Every file's diff, one after the other."""
        return "\n".join(change.diff for change in self.files if change.diff)


def plan_change(config_file: Path, edits: Sequence[Edit]) -> Plan:
    """Make `edits` on `config_file`, a horkos.yaml, and its role files, in memory and in order,
    then check the result as load_config does. Nothing is written.

    The result is checked without the environment, so an override can't hide a problem:
    horkos.yaml must be valid on its own. A plan that changes nothing isn't checked, as it
    writes nothing. Raises ConfigLoadError, as ConfigDocument.load does, when horkos.yaml can't
    be read or parsed.
    """
    config_file = Path(config_file).absolute()
    document = ConfigDocument.load(config_file, shown_as=_shown(config_file))
    problems: list[ConfigProblem] = []
    changed = False
    role_edits: dict[str, WriteRoleFile] = {}
    for edit in edits:
        if isinstance(edit, WriteRoleFile):
            role_edits[edit.path] = edit
            continue
        try:
            changed |= make_edit(document, edit)
        except EditError as error:
            message = f"Can't {_VERBS[edit.kind]} {edit.key}: {error}"
            problems.append(ConfigProblem(edit.key, None, message, None, "edit_failed"))
            break
    text = document.text() if changed else document.original
    files = [_config_change(config_file, document.original, text)]
    for edit in role_edits.values():
        found = role_file_change(edit, config_file.parent)
        if isinstance(found, ConfigProblem):
            problems.append(found)
        else:
            files.append(found)
    if not problems and any(change.changed for change in files):
        problems.extend(_check(config_file, text, [change.path for change in files[1:]]))
    return Plan(config_file, tuple(edits), tuple(files), tuple(problems))


def _config_change(config_file: Path, old: str, new: str) -> FileChange:
    name = config_file.name
    read = fingerprint(old.encode("utf-8"))
    return FileChange(config_file.resolve(), name, old, new, read, preview(old, new, name))


def _check(config_file: Path, text: str, pending: list[Path]) -> list[ConfigProblem]:
    try:
        load_config(config_file, environ={}, text=text, files=pending)
    except ConfigLoadError as error:
        return list(error.problems)
    return []


def _shown(file: Path) -> PurePath:
    """The file as problems name it, as load_config names it: from the current folder."""
    folder = Path.cwd()
    return file.relative_to(folder) if file.is_relative_to(folder) else file
