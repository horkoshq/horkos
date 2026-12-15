"""What an automatic run checks before it starts: the folder, the disk, and the keys.

- The folder: backups.automatic.folder, else backups.destination, else the state folder's backups/.
  A folder you named that isn't there is never created: an unplugged USB disk leaves an empty
  mount point, and making the folder there would fill the system disk with backups you think are
  on the other one. The run waits for it instead (backup.auto-folder-missing). Only the default,
  the state folder's backups/, is made, owner-only, as horkos backup makes it.
- The same disk: a folder on the state folder's device can't survive that disk failing. It's
  allowed, since the default is exactly that, and never hidden. os.stat().st_dev is the "Identifier
  of the device on which this file resides"; Python's docs don't say what it is on Windows, so
  there the drive or volume of the two paths is compared too.
- Free space: at least twice the last automatic backup's size plus 100 MiB, or before the first,
  twice the ledger's and the stored files' size plus 100 MiB, by shutil.disk_usage's `free`.
  Never delete a backup to make room: that's how people lose their last good copy
  (backup.auto-low-disk).
- The keys: keys encrypts to backups.encrypt_to; passphrase reads backup-passphrase from the
  secrets store, never from a prompt, since no one is there (backup.auto-no-passphrase); none
  leaves it plain. Without backups.automatic.encrypt: keys when encrypt_to is set, else none.

Sources, checked 13 Dec 2026: docs.python.org/3.13/library/os.html#os.stat_result.st_dev and
shutil.html#shutil.disk_usage.
"""

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from horkos.backups.encrypt import Keys
from horkos.backups.errors import BackupError
from horkos.backups.keys import NAME
from horkos.backups.settings import backups_folder
from horkos.config import AutomaticBackups, LoadedConfig, resolve_local_path
from horkos.secrets import SecretsError, get_secret

MARGIN = 100 * 1024**2
RETRY = "Horkos will try again in 15 minutes."


@dataclass(frozen=True, slots=True)
class Place:
    """Where automatic backups go, whether horkos.yaml named it, and if it's the state's disk."""

    folder: Path
    named: bool
    same_disk: bool


def place_for(loaded: LoadedConfig, state: Path, auto: AutomaticBackups | None = None) -> Place:
    """Where `loaded`'s automatic backups go, or with `auto`, the settings they're about to have."""
    section = loaded.config.backups
    named = (auto or section.automatic).folder or section.destination
    if named is None:
        folder = backups_folder(state)
    else:
        folder = resolve_local_path(named, home=Path.home(), folder=loaded.folder)
    return Place(folder.absolute(), named is not None, same_disk(folder, state))


def same_disk(folder: Path, state: Path) -> bool:
    """Whether `folder`, or the nearest folder above it that exists, is on `state`'s device."""
    here = next((each for each in (folder, *folder.parents) if each.exists()), folder.anchor)
    try:
        if device(here) != device(state):
            return False
    except OSError:
        return False
    if sys.platform == "win32":  # pragma: no cover - Windows only, covered by CI there
        drive = os.path.splitdrive(Path(here).resolve())[0].lower()
        return drive == os.path.splitdrive(state.resolve())[0].lower()
    return True


def device(path: Path | str) -> int:
    """The device `path` is on: what same_disk compares."""
    return os.stat(path).st_dev


def check_folder(place: Place) -> None:
    """Refuse to start when a named folder isn't there. Never create it."""
    if place.named and not place.folder.is_dir():
        raise BackupError(
            f"The backup folder {place.folder} isn't there. Is the disk plugged in and mounted? "
            f"{RETRY}",
            "plug in and mount the disk, or correct backups.automatic.folder. Horkos never "
            "creates a folder you named.",
            code="backup.auto-folder-missing",
        )


def needed_space(last_size: int | None, state_size: int) -> int:
    """The free space a run needs, in bytes, as the module docstring says."""
    return 2 * (state_size if last_size is None else last_size) + MARGIN


def check_space(folder: Path, needed: int) -> None:
    """Refuse to start when `folder`'s disk has less than `needed` bytes free."""
    free = shutil.disk_usage(folder if folder.is_dir() else folder.parent).free
    if free < needed:
        raise BackupError(
            f"The disk holding {folder} has {_mib(free)} free, and an automatic backup needs "
            f"{_mib(needed)}.",
            f"free some space there; no backup is ever deleted to make room. {RETRY}",
            code="backup.auto-low-disk",
        )


def _mib(size: int) -> str:
    return f"{size / 1024**2:,.0f} MiB"


def mode_of(auto: AutomaticBackups, encrypt_to: tuple[str, ...]) -> str:
    """keys, passphrase or none: the setting, or its default."""
    return auto.encrypt or ("keys" if encrypt_to else "none")


def keys_for(
    auto: AutomaticBackups, encrypt_to: tuple[str, ...], project: str | None
) -> Keys | None:
    """The keys an automatic backup is encrypted with, or None to leave it plain. Never asks."""
    mode = mode_of(auto, encrypt_to)
    if mode == "keys":
        return Keys(recipients=encrypt_to)
    if mode == "none":
        return None
    try:
        found = get_secret(NAME, project)
    except SecretsError:
        found = None
    if found is None or not found.reveal():
        raise BackupError(
            f"Automatic backups are encrypted with a passphrase, and the secret {NAME} isn't set.",
            f"run horkos secret set {NAME}. An automatic backup never asks for it.",
            code="backup.auto-no-passphrase",
        )
    return Keys(passphrase=found)


def encryption_words(auto: AutomaticBackups, encrypt_to: tuple[str, ...]) -> str:
    """How they're encrypted, in words, with no key or passphrase in them."""
    mode = mode_of(auto, encrypt_to)
    if mode == "keys":
        count = len(encrypt_to)
        return f"Encrypted to {count} age key{'' if count == 1 else 's'}."
    if mode == "passphrase":
        return f"Encrypted with the passphrase in the secret {NAME}."
    return "Not encrypted."
