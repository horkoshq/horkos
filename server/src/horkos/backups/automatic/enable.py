"""horkos backup auto enable and disable: turn automatic backups on or off in horkos.yaml.

enable plans the change with the config writer, shows the diff of horkos.yaml, runs the checks the
server will (the folder exists or is the default, the encryption has what it needs, and the
same-disk warning), asks, and only then writes; --yes answers for a script, and without a
terminal it refuses, as every question does. Comments and layout in horkos.yaml are kept, as the
writer guarantees. A running server reads the change at its next start. disable sets enabled to
false the same way, and never deletes a backup: it says where they are.
"""

from functools import partial
from pathlib import Path
from typing import Annotated

import typer

from horkos.backups.age import age_tool
from horkos.backups.automatic.checks import encryption_words, keys_for, place_for
from horkos.backups.errors import BackupError, fail
from horkos.backups.settings import project_facts
from horkos.config import AutomaticBackups, Edit, KeyPath, LoadedConfig, SetValue
from horkos.config.commands import ConfigOption, change
from horkos.output import Console, YesOption
from horkos.state.locate import load, locate

KEY = "backups.automatic"
RESTART = "A running server uses it from its next start: horkos stop, then horkos serve."


def _opt(flag: str, text: str, metavar: str) -> object:
    return typer.Option(flag, help=text, show_default=False, metavar=metavar)


EveryOption = Annotated[
    str | None, _opt("--every", "How often: 1h to 30d, such as 6h or 1d.", "<6h|1d>")
]
AtOption = Annotated[
    str | None, _opt("--at", "A local time, HH:MM, with every in days.", "<HH:MM>")
]
FolderOption = Annotated[
    Path | None, _opt("--folder", "Where they go: a folder that exists, on another disk.", "<dir>")
]
KeepLastOption = Annotated[int | None, _opt("--keep-last", "Keep the newest N, 1 to 1000.", "<N>")]
KeepDaysOption = Annotated[
    int | None, _opt("--keep-days", "And keep every one younger than N days.", "<N>")
]
EncryptOption = Annotated[
    str | None, _opt("--encrypt", "keys (backups.encrypt_to), passphrase or none.", "<mode>")
]


def enable_command(
    out: Console,
    every: EveryOption = None,
    at: AtOption = None,
    folder: FolderOption = None,
    keep_last: KeepLastOption = None,
    keep_days: KeepDaysOption = None,
    encrypt: EncryptOption = None,
    config: ConfigOption = None,
    yes: YesOption = False,
) -> None:
    loaded = load(out, config)
    given = {"every": every, "at": at, "folder": str(folder.absolute()) if folder else None,
             "keep_last": keep_last, "keep_days": keep_days, "encrypt": encrypt}  # fmt: skip
    values = {"enabled": True} | {key: value for key, value in given.items() if value is not None}
    edits: list[Edit] = [
        SetValue(KeyPath.parse(f"{KEY}.{key}"), value) for key, value in values.items()
    ]
    try:
        planned = AutomaticBackups.model_validate(
            loaded.config.backups.automatic.model_dump() | values
        )
    except ValueError:
        planned = None  # The plan shows each problem, in horkos.yaml's words, and stops there.
    checks = None if planned is None else partial(_checks, out, loaded, planned)
    change(out, config, tuple(edits), yes, checks=checks,
           done=lambda file: f"Turned on automatic backups in {file}. {RESTART}",
           unchanged=lambda file: f"Automatic backups are on already in {file}.")  # fmt: skip


def _checks(out: Console, loaded: LoadedConfig, auto: AutomaticBackups) -> None:
    """The server's own checks, before anything is written: refuse what would fail."""
    state = locate(out, loaded.file).folder
    place = place_for(loaded, state, auto)
    encrypt_to = loaded.config.backups.encrypt_to
    try:
        if place.named and not place.folder.is_dir():
            raise BackupError(
                f"The folder {place.folder} isn't there, and Horkos never creates a folder you "
                "name.",
                "make it, on the disk it belongs on, then run this again. Nothing was changed.",
                code="backup.auto-folder-missing",
            )
        keys_for(auto, encrypt_to, project_facts(loaded, state).id)
        if encryption_words(auto, encrypt_to) != "Not encrypted.":
            age_tool()
    except BackupError as error:
        fail(out, error, {"command": "horkos backup auto enable", "applied": False})
    out.emit(f"Backups go to {place.folder}. {encryption_words(auto, encrypt_to)}")
    if place.same_disk:
        out.emit("Warning: that's the same disk as the state folder, so these backups won't "
                 "survive that disk failing. --folder picks a folder on another disk.")  # fmt: skip


def disable_command(out: Console, config: ConfigOption = None, yes: YesOption = False) -> None:
    loaded = load(out, config)
    state = locate(out, loaded.file).folder
    where = place_for(loaded, state).folder
    kept = f"Every automatic backup is kept, in {where}: nothing was deleted."
    change(out, config, (SetValue(KeyPath.parse(f"{KEY}.enabled"), False),), yes,
           done=lambda file: f"Turned off automatic backups in {file}. {kept} {RESTART}",
           unchanged=lambda file: f"They're off already in {file}. {kept}")  # fmt: skip
