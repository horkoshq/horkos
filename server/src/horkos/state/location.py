"""state_folder_for: which state folder, and so which ledger, a command uses. One rule for all.

The state folder is the folder that holds the ledger file, chosen in this order:

1. `--ledger PATH`'s folder, when it's given, with that file as the ledger;
2. `paths.state` from horkos.yaml, read from the folder holding horkos.yaml, with `~` as the home
   folder, and the ledger as `ledger.db` in it;
3. the project's standard state folder: `<root>/projects/<slug>-<6 hex>` under the standard root
   for this system (horkos.state.standard), found by the config's folder, never by its name, and
   made the first time (horkos.state.projects).

`horkos serve`, `horkos stop`, the `horkos ledger` and `horkos state` commands and every later
command go through this one function, so no two commands can disagree about which folder, and so
which lock, they mean. Before a command uses it, the paths in it are checked against Windows' limit
(horkos.state.paths): PathTooLong when they're over it and long paths are off.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from horkos.config import LoadedConfig, resolve_local_path
from horkos.state.paths import long_path_problem, state_path
from horkos.state.projects import PROJECTS, project_folder, slug
from horkos.state.standard import standard_root

LEDGER_NAME = "ledger.db"
"""The ledger file's name in the state folder, when --ledger doesn't name the file."""

type Choice = Literal["--ledger", "paths.state", "standard"]


@dataclass(frozen=True, slots=True)
class StateLocation:
    """A state folder, the ledger file in it, and which rule chose it."""

    folder: Path
    ledger: Path
    chosen_by: Choice
    where: str = ""
    """For paths.state, where it was set, such as horkos.yaml:7:10; for standard, the root."""


def state_folder_for(
    loaded: LoadedConfig | None,
    ledger: Path | None,
    *,
    home: Path,
    environ: Mapping[str, str] | None = None,
) -> StateLocation:
    """The state folder and ledger for `ledger` (the --ledger option), or for the config `loaded`
    when there's none, with `~` as `home` and the standard root from `environ`. Makes the standard
    folder when it's missing. Raises PathTooLong, as the module docstring says, and OSError when
    the standard folder can't be made."""
    if ledger is not None:
        found = StateLocation(ledger.parent, ledger, "--ledger")
    elif loaded is None:
        raise ValueError("a state folder needs --ledger or a config")
    elif (state := loaded.config.paths.state) is not None:
        folder = resolve_local_path(state, home=home, folder=loaded.folder)
        where = str(loaded.source_of("paths.state"))
        found = StateLocation(folder, state_path(folder, LEDGER_NAME), "paths.state", where)
    else:
        root, name = standard_root(environ, home=home), loaded.config.project.name
        _check_length(root / PROJECTS / f"{slug(name)}-000000")  # Before it's made.
        folder = project_folder(root, loaded.folder, name)
        found = StateLocation(folder, state_path(folder, LEDGER_NAME), "standard", str(root))
    _check_length(found.folder, found.ledger)
    return found


def project_id(
    loaded: LoadedConfig, *, home: Path, environ: Mapping[str, str] | None = None
) -> str:
    """The project's id: its folder's name under the standard root, `<slug>-<6 hex>`, made the
    first time. The same with paths.state set, which moves the ledger but not the project's
    identity, so a keychain entry for the project (horkos.secrets) follows it."""
    root = standard_root(environ, home=home)
    return project_folder(root, loaded.folder, loaded.config.project.name).name


def _check_length(folder: Path, ledger: Path | None = None) -> None:
    problem = long_path_problem(folder, ledger or folder / LEDGER_NAME)
    if problem is not None:
        raise problem
