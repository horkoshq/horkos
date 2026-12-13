"""What a backup holds, and what it never holds, each with its reason.

    acme-20261213T153000Z.horkos-backup       a gzip-compressed tar archive (.age when encrypted)
      manifest.json      first: the format, the project, the ledger's numbers, each file's hash
      state/ledger.db    the ledger: one consistent file, with no -wal or -shm (snapshot.py)
      state/project.json which project the state folder belongs to, when it has one
      config/...         horkos.yaml and the role files it names, as they are now: for reference
      logs/...           the log files, only with --with-logs
      manifest.sha256    last: the manifest's own SHA-256, so a damaged manifest is caught too

INCLUDED is the one list of what goes in, each entry with its reason; readers.py has the reader
that copies each one's files into the backup's owner-only work folder, and the archive is built
from those alone. Later units add their data the same way: uploads (P1.3-2) and memory (P5.5)
each add one entry and its reader, and nothing else changes, since verify checks every member
against the manifest whatever it holds.
EXCLUDED names what never goes in, and why. Secrets top that list: they're never in the state
folder, so no backup can hold one (horkos.secrets). The size caps stop a decompression bomb: a
small archive that would fill the disk when read.
"""

from dataclasses import dataclass
from pathlib import Path

from horkos.access.formats import ACCESS_TOKEN
from horkos.logs import FOLDER as LOGS
from horkos.state import LEDGER_NAME
from horkos.state.paths import name_problem
from horkos.state.projects import PROJECT_FILE

MANIFEST, DIGEST = "manifest.json", "manifest.sha256"
LEDGER, PROJECT = f"state/{LEDGER_NAME}", f"state/{PROJECT_FILE}"
CONFIG, LOGS_PREFIX = "config/", f"{LOGS}/"
AUTO_STATUS = "automatic-backups.json"
"""The automatic backups' status file in the state folder (horkos.backups.automatic.status)."""
MAX_MEMBER = 64 * 1024**3
"""The most bytes one member may hold: 64 GiB, far past any ledger, short of filling a disk."""
MAX_TOTAL = 128 * 1024**3
MAX_MEMBERS = 100_000
MAX_MANIFEST = 16 * 1024**2
MAX_NAME = 1024


@dataclass(frozen=True, slots=True)
class Member:
    """One file for the archive: its name there, its copy in the work folder, its size and hash."""

    name: str
    path: Path
    size: int
    sha256: str


@dataclass(frozen=True, slots=True)
class Sources:
    """Where a backup reads from: the state folder, its ledger, and what the options include."""

    state: Path
    ledger: Path
    config_file: Path | None
    role_files: tuple[str, ...]
    """Each role file horkos.yaml names, relative to its folder, as written there."""
    with_config: bool = True
    with_logs: bool = False


@dataclass(frozen=True, slots=True)
class Included:
    """What goes in, under which name, and why. readers.READERS copies it in, by name."""

    name: str
    reason: str


@dataclass(frozen=True, slots=True)
class Excluded:
    """What never goes in, with the names it has in the state folder, and why."""

    what: str
    patterns: tuple[str, ...]
    reason: str


def member_problem(name: str) -> str | None:
    """Why `name` can't be a member of a backup, or None: the names Horkos writes, only."""
    if name in (MANIFEST, DIGEST, LEDGER, PROJECT):
        return None
    if len(name) > MAX_NAME or not name.startswith((CONFIG, LOGS_PREFIX)):
        return "it isn't a name a backup holds"
    parts = name.split("/")
    if any(name_problem(part) for part in parts[1:]) or len(parts) < 2:
        return "a part of it isn't a plain file name"
    if parts[0] == LOGS and len(parts) != 2:
        return "a log file is never in a folder of its own"
    return None


INCLUDED: tuple[Included, ...] = (
    Included(LEDGER, "The room's whole history: every ask, verdict, GO and change."),
    Included(PROJECT, "Which project the state folder belongs to."),
    Included(
        CONFIG,
        "horkos.yaml and its role files as they were, to compare: never restored, "
        "since they usually live in git. Leave them out with --no-config.",
    ),
    Included(
        LOGS_PREFIX,
        "The logs, only with --with-logs: they're large, and a support "
        "request asks for them on their own.",
    ),
)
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
)
