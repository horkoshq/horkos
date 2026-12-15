"""The status file, automatic-backups.json in the state folder: what the automatic runs did.

It holds the last attempt (its time, outcome, reason, error id and duration), the last success
(its time, path, events, last seq, size, whether it's encrypted), the failures in a row, the next
due time, and what pruning deleted last. It holds no secret: no key, no passphrase, no file's
contents. It's owner-only, written atomically (state.holder.write_private), and only while
holding backup.lock, so it has one writer at a time and a reader never sees half of it.

It never decides anything on its own. The folder is the source of truth for when the last backup
was made (schedule.py); this file only explains it, and adds what the folder can't say: an
unchanged room's skip, the failures to wait after, and which encrypted backups and which
.partial file are this project's own. A missing or damaged file is rebuilt from the folder
(rebuild.py), with no failures and no encrypted backups of its own. It describes this machine,
not the room, so no backup holds it (backups.excluded.EXCLUDED).
"""

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, cast

from horkos.backups.contents import AUTO_STATUS
from horkos.state.holder import write_private
from horkos.state.paths import state_path

FORMAT = 1
type Outcome = Literal["made", "skipped", "failed"]


@dataclass(frozen=True, slots=True)
class Attempt:
    """One automatic run that did something: made a backup, skipped it, or failed."""

    time: datetime
    outcome: Outcome
    reason: str
    """made; unchanged or cancelled for a skip; folder-missing, low-disk, no-passphrase or
    failed for a failure."""
    error_id: str = ""
    error_code: str = ""
    message: str = ""
    """What failed, in the error's own words: paths and numbers, never a secret."""
    duration_s: float = 0.0


@dataclass(frozen=True, slots=True)
class Success:
    """The last automatic backup made and verified."""

    time: datetime
    path: str
    events: int | None
    last_seq: int | None
    """The ledger's last seq it holds, or None when it's encrypted and the file was rebuilt."""
    size: int
    encrypted: bool


@dataclass(frozen=True, slots=True)
class Status:
    """The whole file."""

    last_attempt: Attempt | None = None
    last_success: Success | None = None
    failures: int = 0
    """Failed runs in a row; 0 after a success."""
    first_failure_id: str = ""
    failing_logged: bool = False
    """Whether backup.auto_failing was logged for this run of failures: once each."""
    next_due: datetime | None = None
    pruned: tuple[str, ...] = field(default=())
    """The names pruning deleted at the last success."""
    encrypted_made: tuple[str, ...] = field(default=())
    """The encrypted automatic backups this project made and keeps. Their manifests can't be
    read, so this is how retention knows one is this project's, not a same-named project's."""
    writing: str = ""
    """The name of the backup being written, until it's done: the only .partial file in a folder
    outside the state folder that a later run may remove (leftovers.py)."""

    def to_json(self) -> str:
        data = asdict(self)
        data["pruned"], data["encrypted_made"] = list(self.pruned), list(self.encrypted_made)
        return json.dumps({"format": FORMAT, **data}, indent=2, default=_iso) + "\n"


def _iso(value: object) -> str:
    if not isinstance(value, datetime):
        raise TypeError(f"{value!r} can't be written to the status file")
    return value.isoformat()


def path_of(state: Path) -> Path:
    return state_path(state, AUTO_STATUS)


def read_status(state: Path) -> Status | None:
    """The status file, or None when it's missing or damaged: then rebuild it from the folder. A
    field of the wrong type counts as damage."""
    try:
        data = json.loads(path_of(state).read_text(encoding="utf-8"))
        if data["format"] != FORMAT:
            return None
        attempt, success, due = data["last_attempt"], data["last_success"], data["next_due"]
        found = Status(
            Attempt(**_times(attempt)) if attempt else None,
            Success(**_times(success)) if success else None,
            _typed(data["failures"], int),
            _typed(data["first_failure_id"], str),
            _typed(data["failing_logged"], bool),
            datetime.fromisoformat(_typed(due, str)) if due else None,
            _names(data["pruned"]),
            _names(data["encrypted_made"]),
            _typed(data["writing"], str),
        )
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None
    return found


def _typed[T](value: object, kind: type[T]) -> T:
    if not isinstance(value, kind):
        raise TypeError(f"{value!r} isn't a {kind.__name__}")
    return value


def _names(value: object) -> tuple[str, ...]:
    return tuple(_typed(each, str) for each in cast(list[object], _typed(value, list)))


def _times(found: object) -> dict[str, Any]:
    data = dict(cast(dict[str, Any], found))
    return data | {"time": datetime.fromisoformat(data["time"])}


def write_status(state: Path, status: Status) -> None:
    """Write `status`, atomically and owner-only. Only while holding backup.lock."""
    write_private(path_of(state), status.to_json())
