"""Helpers for the role tests: a library role to start from, and a project to load it in."""

from importlib.resources import files
from pathlib import Path, PurePath

from horkos.config import LoadedConfig, load_config

ROLES = str(PurePath("roles", "x"))[:-1]
"""The roles folder with its separator as this platform prints it: roles/, or roles\\ on Windows."""


def posix(text: str) -> str:
    """`text` with paths in the roles folder written with /, as the tests expect everywhere."""
    return text.replace(ROLES, "roles/")


PACKAGE_ROLES = files("horkos.templates").joinpath("data", "roles")
"""The library as the package ships it."""


def library_role(name: str) -> str:
    """A library role's text, from the package's copy."""
    return PACKAGE_ROLES.joinpath(f"{name}.md").read_text(encoding="utf-8")


HEAD = """\
version: 2
project:
  name: Acme Notes
operator:
  name: Dana Ortiz
  handle: dana
repos:
  - id: notes
    path: ~/src/acme-notes
"""


def project(
    folder: Path,
    agents: list[tuple[str, str]],
    roles: dict[str, str],
    *,
    coordinator: str | None = None,
    extra: str = "",
) -> LoadedConfig:
    """Write horkos.yaml with `agents` as (id, role file name) and each role file in `roles`,
    by name, into `folder`, then load it. `coordinator` names the agent that coordinates."""
    (folder / "roles").mkdir(exist_ok=True)
    for name, text in roles.items():
        (folder / "roles" / f"{name}.md").write_text(text, encoding="utf-8", newline="\n")
    lines = [HEAD + extra, "agents:"]
    for agent, role in agents:
        lines += [f"  - id: {agent}", f"    role: roles/{role}.md"]
        if agent == coordinator:
            lines.append("    coordinator: true")
    file = folder / "horkos.yaml"
    file.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return load_config(file, environ={}, cwd=folder)
