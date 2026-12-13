"""When an automatic backup is due: next_due, the every and at settings, and the local time zone.

The folder is the source of truth, not memory: the last automatic backup is the newest file in the
folder named as this project's automatic backups, and the time in its name. A restart, a crash or
a cron run never resets the schedule. next_due is then a pure function:

- no previous backup: now;
- no `at`: the previous backup plus `every`, in real time;
- `at`: the first `at`, in local time, on the day `every` after the previous backup's local day.
  On the day clocks go forward, an `at` in the skipped hour (02:30) runs at the first minute that
  exists after it (03:00). On the day they go back, an `at` that happens twice (01:30) runs at its
  first, once: the next one is due a day later.

Catch-up: a due time depends only on the last backup, so a machine that was asleep or off for a
week makes one backup on waking, and the next one `every` after that: never more than one
catch-up in a row. A wall clock moved backwards only makes the next due time later.

The scheduler compares the wall clock with this every minute, and never sleeps until the due time:
time.monotonic stops while Linux and macOS sleep (CLOCK_MONOTONIC "does not count time that the
system is suspended"; mach_absolute_time "does not increment while the system is asleep") but
counts sleep on Windows (QueryPerformanceCounter counts "the time when the machine was in a sleep
state"), so a long sleep would wake late on two systems out of three.

Local time: adding a timedelta to an aware datetime is wall-clock arithmetic ("no time zone
adjustments are done"), and a wall time in a gap has no instant of its own (PEP 495), so a time is
checked by a round trip through UTC instead. The zone is TZ, else /etc/localtime (Linux, macOS);
Windows has no IANA zone without the tzdata package, so there it's the current UTC offset, read
again at each check: only a backup due inside the changing hour itself can be an hour off.

Sources, checked 13 Dec 2026: docs.python.org/3.13/library/datetime.html, zoneinfo.html and
time.html#time.monotonic, peps.python.org/pep-0495, man7.org clock_gettime(2),
developer.apple.com mach_absolute_time, and learn.microsoft.com "Acquiring high-resolution time
stamps".
"""

import os
from datetime import UTC, datetime, time, timedelta, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from horkos.backups.automatic.status_file import Attempt

DAY = timedelta(days=1)
RETRIES = (timedelta(minutes=15), timedelta(hours=1))
"""After the first failure in a row, try again 15 minutes later; after the second, an hour later;
after more, at the normal schedule from the failed run, and never sooner than 15 minutes."""
FOLDER_RETRY = timedelta(minutes=15)
"""A missing folder, as an unplugged disk, is looked for again every 15 minutes."""
LONGEST_GAP = 24 * 60
"""The most minutes a clock change skips, in minutes: a whole day, as Samoa's in 2011."""


def parse_every(text: str) -> timedelta:
    """`every`, such as 6h or 1d, as the config's Duration type checked it."""
    count = int(text[:-1])
    return timedelta(days=count) if text.endswith("d") else timedelta(hours=count)


def parse_at(text: str | None) -> time | None:
    """`at`, such as 03:30, as a time of day; None without it."""
    if text is None:
        return None
    hours, minutes = text.split(":")
    return time(int(hours), int(minutes))


def next_due(
    last: datetime | None, every: timedelta, at: time | None, now: datetime, zone: tzinfo
) -> datetime:
    """When the next automatic backup is due, in UTC, as the module docstring says."""
    if last is None:
        return now
    if at is None or every % DAY:
        return last + every
    day = last.astimezone(zone).date() + timedelta(days=every.days)
    return first_valid(datetime.combine(day, at, tzinfo=zone))


def due_time(
    newest: datetime | None,
    every: timedelta,
    at: time | None,
    zone: tzinfo,
    now: datetime,
    attempt: Attempt | None = None,
    failures: int = 0,
) -> datetime:
    """When the next run is due: next_due from the newest automatic backup, put off a full
    interval after an unchanged room's skip, and to the retry time after a failure."""
    due = next_due(newest, every, at, now, zone)
    if attempt is None or attempt.outcome == "made":
        return due
    if attempt.outcome == "skipped":
        if attempt.reason != "unchanged":
            return due
        return max(due, next_due(attempt.time, every, at, now, zone))
    if attempt.reason == "folder-missing":
        retry = attempt.time + FOLDER_RETRY
    elif failures <= len(RETRIES):
        retry = attempt.time + RETRIES[max(failures, 1) - 1]
    else:
        retry = max(attempt.time + RETRIES[0], next_due(attempt.time, every, at, now, zone))
    return max(due, retry)


def exists(wall: datetime) -> bool:
    """Whether the local wall time `wall` happens: False in the hour clocks skip."""
    back = wall.astimezone(UTC).astimezone(wall.tzinfo)
    return back.replace(tzinfo=None) == wall.replace(tzinfo=None)


def first_valid(wall: datetime) -> datetime:
    """`wall` in UTC, or the first minute after it that exists; the first of a repeated time."""
    for minute in range(LONGEST_GAP + 1):  # pragma: no branch - a day always has a valid minute.
        candidate = wall + timedelta(minutes=minute)
        if exists(candidate):
            return candidate.replace(fold=0).astimezone(UTC)
    raise ValueError(f"{wall} has no valid minute after it")  # pragma: no cover


def local_zone(environ: dict[str, str] | None = None, localtime: Path | None = None) -> tzinfo:
    """This machine's time zone, as the module docstring says."""
    name = (os.environ if environ is None else environ).get("TZ", "").lstrip(":")
    if name:
        try:
            return ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError):
            pass  # A POSIX rule or a path, which ZoneInfo can't read: the file below can.
    file = Path("/etc/localtime") if localtime is None else localtime
    try:
        with file.open("rb") as data:
            return ZoneInfo.from_file(data, key="localtime")
    except (OSError, ValueError):
        return datetime.now(UTC).astimezone().tzinfo or UTC
