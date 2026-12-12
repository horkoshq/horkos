"""The fake clock: every date in the sample repo comes from here, never from the real time.

A commit or tag hashes its author and committer dates, so a date taken from the real clock would
change every SHA on every run. The clock starts at a fixed moment and moves forward a fixed step
for every commit, tag, rebase, amend and cherry-pick, so the history reads like a working day:
9:00, 9:07, 9:14, and so on.

A rebase or an amend gets its own new committer date from the clock and keeps the author date,
as a real one does, so the rebased commits differ from the originals exactly as they would in
life. Dates are given to git in its internal format, `@<seconds since the epoch> +0000`, which
git's manual says it reads as a raw timestamp in every case. Source, checked 12 Dec 2026:
git-commit(1), DATE FORMATS, https://git-scm.com/docs/git-commit#_date_formats
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

START = datetime(2026, 1, 5, 9, 0, tzinfo=UTC)
"""The moment of the first commit: Monday 5 January 2026, 9:00 UTC."""

STEP = timedelta(minutes=7)
"""How far the clock moves for each step."""


def git_date(moment: datetime) -> str:
    """`moment` in git's internal date format, always in +0000."""
    return f"@{int(moment.timestamp())} +0000"


@dataclass(slots=True)
class Clock:
    """A clock that only moves when a step asks it for the time."""

    now: datetime = START

    def next(self) -> str:
        """The time for this step, in git's format, then move the clock forward one step."""
        moment = self.now
        self.now += STEP
        return git_date(moment)

    @classmethod
    def after(cls, seconds: int) -> "Clock":
        """A clock whose next step comes one step after `seconds` since the epoch: how a
        repository opened again carries on after its newest date."""
        return cls(datetime.fromtimestamp(seconds, UTC) + STEP)
