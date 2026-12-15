"""What a backup never holds, each with the names it has in the state folder and why.

Secrets top the list: they're never in the state folder, so no backup can hold one
(horkos.secrets). The files folder is held only in part: each stored file the backup's ledger
records (contents.FILES), never an upload in progress or bytes no record names.
"""

from dataclasses import dataclass

from horkos.access.formats import ACCESS_TOKEN
from horkos.backups.contents import AUTO_STATUS
from horkos.files.store import FOLDER, INCOMING
from horkos.state import LEDGER_NAME


@dataclass(frozen=True, slots=True)
class Excluded:
    """What never goes in, with the names it has in the state folder, and why."""

    what: str
    patterns: tuple[str, ...]
    reason: str


EXCLUDED: tuple[Excluded, ...] = (
    Excluded(
        "Secrets",
        (),
        "They're never in the state folder: they live in the OS keychain or "
        "the environment. Set them again after moving: horkos secret list names them.",
    ),
    Excluded("The lock", ("server.lock", "backup.lock"), "It describes a running process."),
    Excluded("server.json", ("server.json",), "It describes a running process."),
    Excluded("The access token", (ACCESS_TOKEN,), "Whoever holds it can use the room."),
    Excluded(
        "The ledger's -wal and -shm",
        (f"{LEDGER_NAME}-wal", f"{LEDGER_NAME}-shm"),
        "The ledger is copied as one consistent file, which needs neither.",
    ),
    Excluded(
        "Migration backups",
        (f"{LEDGER_NAME}.v*.bak*",),
        "Old versions of the ledger, kept beside it until you delete them.",
    ),
    Excluded("The backups folder", ("backups",), "A backup never holds other backups."),
    Excluded(
        "The automatic backups' status",
        (AUTO_STATUS,),
        "It describes this machine's schedule and folder, not the room.",
    ),
    Excluded(
        "Restore and backup leftovers",
        (".restore-*", ".horkos-work-*"),
        "A restore's or a backup's own working files, removed when it ends.",
    ),
    Excluded(
        "Uploads in progress",
        (f"{FOLDER}/{INCOMING}",),
        "An upload that hasn't finished isn't a file yet; it's recorded only once it has.",
    ),
    Excluded(
        "Stored files no record names",
        (),
        "The bytes of a refused or unfinished upload. The server removes them at its next start.",
    ),
)
