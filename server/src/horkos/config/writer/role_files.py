"""Reading each role file a change writes, as it is before the change: its text, if it's there,
and its fingerprint. A link is followed, and the file it ends at is the one written, so a link
inside the config's folder stays a link."""

from pathlib import Path

from horkos.config.document import preview
from horkos.config.loader import ConfigProblem, resolve_relative_file
from horkos.config.writer.edits import WriteRoleFile
from horkos.config.writer.file_change import FileChange
from horkos.config.writer.fingerprint import fingerprint, read_bytes


def role_file_change(edit: WriteRoleFile, folder: Path) -> FileChange | ConfigProblem:
    """The change `edit` makes to its role file in `folder`, or the problem that stops it."""
    real = resolve_relative_file(edit.path, folder=folder).resolve()
    if not real.is_relative_to(folder.resolve()):
        message = f"{edit.path} is behind a link to {real}, outside the folder of horkos.yaml."
        return _problem("role_file_outside", message, "Write the role file inside that folder.")
    if real.is_dir():
        return _problem("role_file_not_file", f"{edit.path} is a folder, not a file.", None)
    try:
        data = read_bytes(real)
        old = data.decode("utf-8") if data is not None else None
    except OSError as error:
        message = f"{edit.path} can't be read: {error.strerror or error}."
        return _problem("role_file_unreadable", message, "Check that you can read it.")
    except UnicodeDecodeError:
        message = f"{edit.path} isn't UTF-8 text, so it can't be put back if writing fails."
        return _problem("role_file_not_utf8", message, "Save it as UTF-8 first.")
    diff = preview(old or "", edit.text, edit.path)
    return FileChange(real, edit.path, old, edit.text, fingerprint(data), diff)


def _problem(code: str, message: str, fix: str | None) -> ConfigProblem:
    return ConfigProblem(None, None, message, fix, code)
