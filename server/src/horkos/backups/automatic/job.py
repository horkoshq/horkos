"""Job: everything one automatic run needs, read from horkos.yaml and the state folder once; and
Outcome, what a run did."""

from dataclasses import dataclass
from datetime import datetime, time, timedelta, tzinfo
from pathlib import Path

from horkos.backups.automatic.checks import Place, place_for
from horkos.backups.automatic.retention import Expired
from horkos.backups.automatic.schedule import local_zone, parse_at, parse_every
from horkos.backups.contents import Sources
from horkos.backups.manifest import ProjectFacts
from horkos.backups.settings import project_facts, slug_of, sources
from horkos.backups.verify import Verified
from horkos.config import AutomaticBackups, LoadedConfig


@dataclass(frozen=True, slots=True)
class Job:
    """What to back up, where to, with which rules, and in which time zone."""

    sources: Sources
    project: ProjectFacts
    slug: str
    place: Place
    auto: AutomaticBackups
    encrypt_to: tuple[str, ...]
    zone: tzinfo

    @property
    def every(self) -> timedelta:
        return parse_every(self.auto.every)

    @property
    def at(self) -> time | None:
        return parse_at(self.auto.at)


def job_for(
    loaded: LoadedConfig, state: Path, ledger: Path | None = None, zone: tzinfo | None = None
) -> Job:
    """The job for the project `loaded` configures, whose state folder is `state`."""
    section = loaded.config.backups
    project = project_facts(loaded, state)
    return Job(
        sources(loaded, state, ledger, with_logs=section.automatic.with_logs),
        project,
        slug_of(project, state),
        place_for(loaded, state),
        section.automatic,
        section.encrypt_to,
        zone or local_zone(),
    )


@dataclass(frozen=True, slots=True)
class Outcome:
    """What one run did: made, skipped, failed or dry-run; why; and when the next is due."""

    outcome: str
    reason: str
    """made; not-due, unchanged or cancelled for a skip; folder-missing, low-disk,
    no-passphrase or failed for a failure; due or not-due for a dry run."""
    due: datetime
    made: Verified | None = None
    error: BaseException | None = None
    error_id: str = ""
    pruned: tuple[Expired, ...] = ()
    """What pruning deleted; with a dry run, what it would."""
    needed: int = 0
    """The free space the run needs, in bytes, for a dry run."""
