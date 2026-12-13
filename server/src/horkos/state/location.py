"""state_folder_for: which state folder, and so which ledger, a command uses. One rule for all.

The state folder is the folder that holds the ledger file: the folder of `--ledger PATH` when
it's given, or else `paths.state` from horkos.yaml, with the ledger as `ledger.db` in it.
`horkos serve`, the `horkos ledger` commands and every later command go through this one
function, so no two commands can disagree about which folder, and so which lock, they mean.

A standard state folder for each operating system comes with P1.1-3. Until then, with neither
`--ledger` nor `paths.state`, there is no state folder, and the command says how to name one.
"""

from dataclasses import dataclass
from pathlib import Path

from horkos.config import LoadedConfig, resolve_local_path

LEDGER_NAME = "ledger.db"
"""The ledger file's name in the state folder, when --ledger doesn't name the file."""


class NoStateFolder(Exception):  # noqa: N818 (named for what is missing)
    """Neither --ledger nor paths.state says where the state folder is."""


@dataclass(frozen=True, slots=True)
class StateLocation:
    """A state folder and the ledger file in it."""

    folder: Path
    ledger: Path


def state_folder_for(
    loaded: LoadedConfig | None, ledger: Path | None, *, home: Path
) -> StateLocation:
    """The state folder and ledger for `ledger` (the --ledger option) or the config's paths.state,
    read from `loaded`'s folder, with `~` as `home`. Raises NoStateFolder when there's neither."""
    if ledger is not None:
        return StateLocation(ledger.parent, ledger)
    state = loaded.config.paths.state if loaded is not None else None
    if loaded is None or state is None:
        raise NoStateFolder
    folder = resolve_local_path(state, home=home, folder=loaded.folder)
    return StateLocation(folder, folder / LEDGER_NAME)
