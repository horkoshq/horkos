"""Checks that each agent's role file is a file inside the folder that holds horkos.yaml.

A symlink is followed, but must end inside that folder: a role file is read into an agent's
instructions, so it can't be a way to read files from anywhere else on the machine. A pending
file, one the config writer is about to write, counts as a file that's there.
"""

from collections.abc import Collection
from pathlib import Path
from typing import Literal, cast

from horkos.config.loader.errors import ConfigProblem
from horkos.config.loader.layers import Layered
from horkos.config.loader.resolve import resolve_relative_file
from horkos.config.loader.sources import KeyPath


def role_file_problems(
    layered: Layered, folder: Path, invalid: Collection[KeyPath], pending: Collection[Path] = ()
) -> list[ConfigProblem]:
    """A problem for each role that names no file inside `folder`. Roles in `invalid`, which
    already have a problem, aren't checked again. `pending` holds the resolved paths of files
    about to be written."""
    agents: object = layered.data.get("agents")
    problems: list[ConfigProblem] = []
    for index, agent in enumerate(cast(list[object], agents) if isinstance(agents, list) else []):
        path = KeyPath(("agents", index, "role"))
        role = cast(dict[str, object], agent).get("role") if isinstance(agent, dict) else None
        if path in invalid or not isinstance(role, str):
            continue
        found = _check(role.strip(), folder, pending)
        if found is not None:
            code, message, fix = found
            source = layered.origins[path].value
            problems.append(ConfigProblem(path, source, message, fix, code))
    return problems


def _check(role: str, folder: Path, pending: Collection[Path]) -> tuple[str, str, str] | None:
    """What's wrong with the role file `role`, as a code, a message and a fix, or None."""
    found = file_problem(role, folder, pending)
    if found == "missing":
        message = f"The role file {role} doesn't exist. It's read from {folder}."
        return "role_file_missing", message, "Create it, or correct the path."
    if found == "outside":
        real = resolve_relative_file(role, folder=folder).resolve()
        message = f"{role} is a link to {real}, outside the folder that holds horkos.yaml."
        return "role_file_outside", message, "Copy the file into that folder, or link inside it."
    if found is not None:
        message = (
            f"{role} is a folder, not a file." if found == "folder" else f"{role} isn't a file."
        )
        return "role_file_not_file", message, "Point role at a Markdown file."
    return None


type FileProblem = Literal["missing", "outside", "folder", "not_file"]
"""Why a RelativeFile names no file inside the folder: it doesn't exist, it's a link that ends
outside the folder, it's a folder, or it's something else, such as a device."""


def file_problem(value: str, folder: Path, pending: Collection[Path] = ()) -> FileProblem | None:
    """Why the RelativeFile `value` names no file inside `folder`, or None when it does. A path
    in `pending`, a file about to be written, counts as a file that's there."""
    file = resolve_relative_file(value, folder=folder)
    real = file.resolve()
    if not file.exists() and real not in pending:
        return "missing"
    if not real.is_relative_to(folder.resolve()):
        return "outside"
    if real in pending and not real.is_dir():
        return None
    if not real.is_file():
        return "folder" if real.is_dir() else "not_file"
    return None
