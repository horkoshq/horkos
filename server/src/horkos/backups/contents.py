"""What a backup holds, each with its reason, and the names its members may have.

    acme-20261213T153000Z.horkos-backup       a gzip-compressed tar archive (.age when encrypted)
      manifest.json      first: the format, the project, the ledger's numbers, each file's hash
      state/ledger.db    the ledger: one consistent file, with no -wal or -shm (snapshot.py)
      state/project.json which project the state folder belongs to, when it has one
      state/files/sha256/9f/9f86...  each file the ledger records, once, by its SHA-256
      config/...         horkos.yaml and the role files it names, as they are now: for reference
      logs/...           the log files, only with --with-logs
      manifest.sha256    last: the manifest's own SHA-256, so a damaged manifest is caught too

INCLUDED is the one list of what goes in, each entry with its reason; readers.py has the reader
that gathers each one's files, and the archive is built from those alone. Later units add their
data the same way: files (P1.3-6e) and memory (P5.5) each add one entry and its reader, since
verify checks every member against the manifest whatever it holds. excluded.py names what never
goes in, and why. The size caps stop a decompression bomb: a small archive that would fill the
disk when read.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from horkos.logs import FOLDER as LOGS
from horkos.state import LEDGER_NAME
from horkos.state.paths import name_problem
from horkos.state.projects import PROJECT_FILE

MANIFEST, DIGEST = "manifest.json", "manifest.sha256"
LEDGER, PROJECT = f"state/{LEDGER_NAME}", f"state/{PROJECT_FILE}"
CONFIG, LOGS_PREFIX, FILES = "config/", f"{LOGS}/", "state/files/"
STORED_NAME = re.compile(r"state/files/sha256/([0-9a-f]{2})/\1[0-9a-f]{62}")
"""A file member's only shape: named as the store names it, the folder its hash's first two."""
AUTO_STATUS = "automatic-backups.json"
"""The automatic backups' status file in the state folder (horkos.backups.automatic.status)."""
MAX_MEMBER = 64 * 1024**3
"""The most bytes one member may hold: 64 GiB, far past any ledger, short of filling a disk."""
MAX_TOTAL = 128 * 1024**3
MAX_MEMBERS = 1_000_000
"""A project can hold many files, one member each. Each member is checked as it streams, before a
byte of it is read, so this cap still stops an archive of endless tiny members."""
MAX_MANIFEST = 256 * 1024**2
"""The manifest lists every member, about 230 bytes each: a million members fit."""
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


def member_problem(name: str) -> str | None:
    """Why `name` can't be a member of a backup, or None: the names Horkos writes, only."""
    if name in (MANIFEST, DIGEST, LEDGER, PROJECT):
        return None
    if name.startswith(FILES):
        return None if STORED_NAME.fullmatch(name) else "it isn't a stored file's name"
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
        FILES,
        "Every file the backup's ledger records, once each by its SHA-256: the room's "
        "uploads and attachments.",
    ),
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
