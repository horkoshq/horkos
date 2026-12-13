"""automatic_status(): everything `horkos backup auto` shows, the one screen that answers "am I
covered?". It reads horkos.yaml, the status file and the folder, and changes nothing, so it works
whether or not a server runs. `horkos doctor`'s check (P1.16-2) will call it too.

The scheduler runs inside the server, which reads horkos.yaml when it starts: so it's running
when the state folder's lock is held by a server (state.lock.running_server, which trusts
server.json only under the lock) that started after horkos.yaml last changed.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from horkos.backups.automatic.checks import Place, encryption_words
from horkos.backups.automatic.job import job_for
from horkos.backups.automatic.retention import Ours
from horkos.backups.automatic.run import look
from horkos.backups.automatic.status_file import Status
from horkos.config import AutomaticBackups, LoadedConfig
from horkos.state.lock import running_server

type Scheduler = str
"""running, restart (a server runs, but started before horkos.yaml changed) or stopped."""


@dataclass(frozen=True, slots=True)
class AutoStatus:
    """The automatic backups of one project, as they stand."""

    auto: AutomaticBackups
    place: Place
    encryption: str
    status: Status
    kept: tuple[Ours, ...]
    next_due: datetime | None
    scheduler: Scheduler
    problem: str
    """The first line when something's wrong, with its fix; empty when nothing is."""


def automatic_status(
    loaded: LoadedConfig, state: Path | None, now: datetime | None = None
) -> AutoStatus:
    """The automatic backups' status for `loaded`'s project, whose state folder is `state`, or
    None when it hasn't been made yet."""
    section = loaded.config.backups
    encryption = encryption_words(section.automatic, section.encrypt_to)
    if state is None:
        return AutoStatus(section.automatic, Place(Path(), False, True), encryption, Status(), (),
                          None, "stopped", "")  # fmt: skip
    clock = now or datetime.now(UTC)
    job = job_for(loaded, state)
    status, found, due = look(job, clock)
    place = job.place
    status_due = due if section.automatic.enabled else None
    return AutoStatus(
        section.automatic,
        place,
        encryption,
        status,
        tuple(found),
        status_due,
        _scheduler(loaded, state),
        _problem(section.automatic, place, status),
    )


def _scheduler(loaded: LoadedConfig, state: Path) -> Scheduler:
    holder = running_server(state)
    if holder is None or holder.purpose != "server":
        return "stopped"
    try:
        changed = datetime.fromtimestamp(loaded.file.stat().st_mtime, UTC)
    except OSError:
        return "running"
    return "restart" if changed > holder.started else "running"


def _problem(auto: AutomaticBackups, place: Place, status: Status) -> str:
    attempt = status.last_attempt
    if status.failures and attempt is not None:
        count = status.failures
        which = "backup" if count == 1 else f"{count} automatic backups"
        head = "The last automatic backup failed" if count == 1 else f"The last {which} failed"
        return (f"! {head}. The latest error: {attempt.message} Run horkos logs --error "
                f"{attempt.error_id}.")  # fmt: skip
    if auto.enabled and place.named and not place.folder.is_dir():
        return (f"! The backup folder {place.folder} isn't there. Is the disk plugged in and "
                "mounted?")  # fmt: skip
    return ""
