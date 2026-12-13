"""rebuilt(): a status from the folder alone, when the status file is missing or damaged.

The newest of this project's plain automatic backups becomes the last success, read without
decrypting anything, with no failures. Its record of encrypted backups is empty: an encrypted
backup's manifest can't say which project made it, so after a rebuild, retention leaves the
encrypted ones it finds alone rather than risk a same-named project's.
"""

from datetime import datetime
from pathlib import Path

from horkos.backups.automatic.status_file import Status, Success
from horkos.backups.listing import peek


def rebuilt(newest: Path | None, created: datetime | None) -> Status:
    """A status from the folder alone: its newest automatic backup as the last success, read
    without decrypting anything, and no failures."""
    if newest is None or created is None:
        return Status()
    manifest = None if newest.name.endswith(".age") else peek(newest)
    facts = manifest.ledger if manifest is not None else None
    success = Success(
        created,
        str(newest),
        facts.events if facts else None,
        facts.last_seq if facts else None,
        newest.stat().st_size,
        newest.name.endswith(".age"),
    )
    return Status(last_success=success)
