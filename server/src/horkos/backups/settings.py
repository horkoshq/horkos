"""The backups config section, resolved: where backups go, and the keys they're encrypted to.

The section's model is horkos.config.BackupsSection (config/sections/backups.py, with the other
sections, as every section of horkos.yaml is); this module turns it into paths and keys. The
default folder is `backups/` in the state folder, owner-only (0700): every backup a restore makes
first goes there, whatever destination says, so `horkos restore --undo` always finds it beside the
state it protects. Keep copies on another disk too: a backup on the same disk doesn't survive it.
"""

from dataclasses import dataclass
from pathlib import Path

from horkos.backups.archive import PRE_RESTORE
from horkos.backups.contents import Sources
from horkos.backups.manifest import ProjectFacts
from horkos.config import LoadedConfig, resolve_local_path
from horkos.state import LEDGER_NAME, project_id
from horkos.state.projects import read_project

FOLDER = "backups"


@dataclass(frozen=True, slots=True)
class Settings:
    """Where this project's backups go, and who they're encrypted to without --to or --encrypt."""

    folder: Path
    encrypt_to: tuple[str, ...]


def backups_folder(state: Path) -> Path:
    """The state folder's own backups folder."""
    return state / FOLDER


def resolve(loaded: LoadedConfig | None, state: Path) -> Settings:
    """The section's settings, with `~` and relative paths read as horkos.yaml's are."""
    if loaded is None:
        return Settings(backups_folder(state), ())
    section = loaded.config.backups
    folder = backups_folder(state)
    if section.destination is not None:
        folder = resolve_local_path(section.destination, home=Path.home(), folder=loaded.folder)
    return Settings(folder, section.encrypt_to)


def sources(
    loaded: LoadedConfig | None,
    state: Path,
    ledger: Path | None = None,
    *,
    with_config: bool = True,
    with_logs: bool = False,
) -> Sources:
    """What a backup of `state` reads: its ledger, and horkos.yaml with its role files."""
    roles = tuple(agent.role for agent in loaded.config.agents) if loaded else ()
    return Sources(
        state,
        ledger or state / LEDGER_NAME,
        loaded.file if loaded else None,
        roles,
        with_config,
        with_logs,
    )


def project_facts(loaded: LoadedConfig | None, state: Path) -> ProjectFacts:
    """Which project `state` belongs to: its project.json in a standard state folder, whose
    name is the id, or else the config's own id, which paths.state doesn't change."""
    found = read_project(state)
    if found is not None:
        return ProjectFacts(state.name, found.name, str(found.config_folder))
    if loaded is None:
        return ProjectFacts(None, None, None)
    identity = project_id(loaded, home=Path.home())
    return ProjectFacts(identity, loaded.config.project.name, str(loaded.folder))


def slug_of(project: ProjectFacts, state: Path) -> str:
    """The project's slug, which its backups' names start with: its id without the 6 hex after
    the last hyphen, or the state folder's name when it has no id."""
    return state.name if project.id is None else project.id.rsplit("-", 1)[0]


__all__ = ["PRE_RESTORE"]
