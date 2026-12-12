"""Checks that each agent's role file is a file inside the folder that holds horkos.yaml.

A symlink is followed, but must end inside that folder: a role file is read into an agent's
instructions, so it can't be a way to read files from anywhere else on the machine.
"""

from collections.abc import Collection
from pathlib import Path
from typing import cast

from horkos.config.loader.errors import ConfigProblem
from horkos.config.loader.layers import Layered
from horkos.config.loader.resolve import resolve_relative_file
from horkos.config.loader.sources import KeyPath


def role_file_problems(
    layered: Layered, folder: Path, invalid: Collection[KeyPath]
) -> list[ConfigProblem]:
    """A problem for each role that names no file inside `folder`. Roles in `invalid`, which
    already have a problem, aren't checked again."""
    agents: object = layered.data.get("agents")
    problems: list[ConfigProblem] = []
    for index, agent in enumerate(cast(list[object], agents) if isinstance(agents, list) else []):
        path = KeyPath(("agents", index, "role"))
        role = cast(dict[str, object], agent).get("role") if isinstance(agent, dict) else None
        if path in invalid or not isinstance(role, str):
            continue
        found = _check(role.strip(), folder)
        if found is not None:
            code, message, fix = found
            source = layered.origins[path].value
            problems.append(ConfigProblem(path, source, message, fix, code))
    return problems


def _check(role: str, folder: Path) -> tuple[str, str, str] | None:
    """What's wrong with the role file `role`, as a code, a message and a fix, or None."""
    file = resolve_relative_file(role, folder=folder)
    if not file.exists():
        message = f"The role file {role} doesn't exist. It's read from {folder}."
        return "role_file_missing", message, "Create it, or correct the path."
    real = file.resolve()
    if not real.is_relative_to(folder.resolve()):
        message = f"{role} is a link to {real}, outside the folder that holds horkos.yaml."
        return "role_file_outside", message, "Copy the file into that folder, or link inside it."
    if not real.is_file():
        message = f"{role} is a folder, not a file." if real.is_dir() else f"{role} isn't a file."
        return "role_file_not_file", message, "Point role at a Markdown file."
    return None
