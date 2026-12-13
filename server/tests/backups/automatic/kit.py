"""The automatic backups tests' kit: a fake clock that create_backup names its backups by, a job
built around tests.backups.kit's project, and the two time zones the daylight saving cases use,
built from their POSIX rules so they're the same on every system, Windows included, which has no
time zone database without the tzdata package."""

import io
import struct
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, tzinfo
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from horkos.backups.automatic.checks import Place
from horkos.backups.automatic.job import Job
from horkos.config import AutomaticBackups
from tests.backups.kit import Built

START = datetime(2026, 12, 1, 3, 30, tzinfo=UTC)


def posix_zone(rule: str, standard: str, offset: int) -> ZoneInfo:
    """A zone that follows the POSIX TZ `rule` at every time: a TZif version 2 file with no
    transitions of its own and the rule as its footer (RFC 9636, sections 3 and 3.3)."""
    names = standard.encode() + b"\0"

    def block() -> bytes:
        header = b"TZif2" + b"\0" * 15 + struct.pack(">6l", 0, 0, 0, 0, 1, len(names))
        return header + struct.pack(">lBB", offset, 0, 0) + names

    data = block() + block() + b"\n" + rule.encode() + b"\n"
    return ZoneInfo.from_file(io.BytesIO(data), key=rule)


TORONTO = posix_zone("EST5EDT,M3.2.0,M11.1.0", "EST", -5 * 3600)
"""America/Toronto since 2007: clocks go forward at 02:00 on March's second Sunday, and back at
02:00 on November's first."""
LONDON = posix_zone("GMT0BST,M3.5.0/1,M10.5.0", "GMT", 0)
"""Europe/London: forward at 01:00 on March's last Sunday, back at 02:00 on October's last."""


@dataclass
class Clock:
    """The wall clock, as the tests set it: run_scheduled reads it, and create_backup names each
    backup by it."""

    now: datetime = START

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> datetime:
        self.now += timedelta(**delta)
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    found = Clock()
    monkeypatch.setattr("horkos.backups.create.utc_now", found)
    return found


def job_of(built: Built, folder: Path | None = None, *, named: bool = True, zone: tzinfo = UTC,
           encrypt_to: tuple[str, ...] = (), **auto: Any) -> Job:  # fmt: skip
    """A job for `built`'s project, into `folder` (made when `named` is False, as the default
    folder is), with the automatic settings `auto`."""
    where = folder or built.root / "auto-backups"
    if not named:
        where.mkdir(parents=True, exist_ok=True)
    settings = AutomaticBackups.model_validate({"enabled": True, **auto})
    place = Place(where, named, True)
    return Job(built.sources(), built.project, "acme", place, settings, encrypt_to, zone)


def names(folder: Path) -> list[str]:
    """Every name in `folder`, sorted: what's there, hidden files included."""
    return sorted(each.name for each in folder.iterdir()) if folder.is_dir() else []


def automatic(folder: Path) -> list[str]:
    """The automatic backups' names in `folder`, oldest first."""
    return [name for name in names(folder) if name.startswith("acme-auto-")]


__all__ = ["UTC"]
