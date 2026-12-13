"""next_due and due_time: when an automatic backup is due, across daylight saving, a laptop's
sleep, a wall clock moved backwards, an idle room and a run of failures."""

from datetime import UTC, datetime, time, timedelta, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pytest
from hypothesis import given
from hypothesis import strategies as st

from horkos.backups.automatic.schedule import (
    due_time,
    exists,
    local_zone,
    next_due,
    parse_at,
    parse_every,
)
from horkos.backups.automatic.status_file import Attempt
from tests.backups.automatic.kit import LONDON, TORONTO

DAY, HOUR = timedelta(days=1), timedelta(hours=1)
ZONES: list[tzinfo] = [UTC, TORONTO, LONDON]
moments = st.datetimes(datetime(2020, 1, 1), datetime(2040, 1, 1), timezones=st.just(UTC))
everies = st.one_of(st.integers(1, 720).map(lambda n: timedelta(hours=n)),
                    st.integers(1, 30).map(lambda n: timedelta(days=n)))  # fmt: skip
ats = st.one_of(st.none(), st.times().map(lambda t: time(t.hour, t.minute)))


def local(zone: tzinfo, *parts: int) -> datetime:
    return datetime(*parts, tzinfo=zone).astimezone(UTC)  # pyright: ignore[reportArgumentType]


@given(moments, everies, ats, st.sampled_from(ZONES), st.integers(0, 10_000))
def test_never_earlier_than_every_after_the_last_nor_more_than_one_catch_up(
    last: datetime, every: timedelta, at: time | None, zone: tzinfo, hours_asleep: int
) -> None:
    """The danger: backups piling up, or several catch-ups in a row after a long sleep."""
    at = at if every % DAY == timedelta(0) else None
    now = last + timedelta(hours=hours_asleep)
    due = next_due(last, every, at, now, zone)
    if at is None:
        assert due == last + every
    else:
        assert due.astimezone(zone).date() == last.astimezone(zone).date() + every
        assert due > last
    # A catch-up made now is the last one: the next is a full interval later, never at once.
    caught_up = max(now, due)
    assert next_due(caught_up, every, at, caught_up, zone) > caught_up


@given(moments, st.sampled_from(ZONES))
def test_with_no_backup_yet_one_is_due_now(now: datetime, zone: tzinfo) -> None:
    assert next_due(None, DAY, time(3, 30), now, zone) == now


@pytest.mark.parametrize(
    ("zone", "last", "at", "expected"),
    [
        # Spring forward: 02:30 doesn't exist, so the first minute after it that does, 03:00.
        (TORONTO, (2026, 3, 7, 2, 30), time(2, 30), (2026, 3, 8, 3, 0)),
        (LONDON, (2026, 3, 28, 1, 30), time(1, 30), (2026, 3, 29, 2, 0)),
        # Fall back: 01:30 happens twice; it runs at the first, and once.
        (TORONTO, (2026, 10, 31, 1, 30), time(1, 30), (2026, 11, 1, 1, 30)),
        (LONDON, (2026, 10, 24, 1, 30), time(1, 30), (2026, 10, 25, 1, 30)),
        # A day either side keeps its time, in the new offset.
        (TORONTO, (2026, 3, 8, 3, 0), time(2, 30), (2026, 3, 9, 2, 30)),
        (LONDON, (2026, 10, 25, 1, 30), time(1, 30), (2026, 10, 26, 1, 30)),
    ],
)
def test_daylight_saving_days(zone: tzinfo, last: tuple[int, ...], at: time,
                              expected: tuple[int, ...]) -> None:  # fmt: skip
    """The danger: a backup skipped on the day clocks go forward, or made twice when they go
    back."""
    previous = local(zone, *last)
    due = next_due(previous, DAY, at, previous, zone)
    assert due == local(zone, *expected)
    assert due.astimezone(zone).fold == 0
    after = next_due(due, DAY, at, due, zone)
    assert after.astimezone(zone).date() == due.astimezone(zone).date() + DAY


def test_the_fall_back_hour_happens_twice_and_is_the_first() -> None:
    first, second = (datetime(2026, 11, 1, 1, 30, fold=f, tzinfo=TORONTO) for f in (0, 1))
    assert second.astimezone(UTC) - first.astimezone(UTC) == HOUR
    due = next_due(local(TORONTO, 2026, 10, 31, 1, 30), DAY, time(1, 30), first, TORONTO)
    assert due == first.astimezone(UTC)
    assert not exists(datetime(2026, 3, 8, 2, 30, tzinfo=TORONTO))


def test_a_wall_clock_moved_backwards_only_makes_the_next_due_later() -> None:
    """The danger: a clock set back an hour making a second backup of the same hour, or a crash."""
    last = datetime(2026, 12, 13, 12, tzinfo=UTC)
    earlier = last - timedelta(hours=5)
    assert next_due(last, 6 * HOUR, None, earlier, UTC) == last + 6 * HOUR
    assert due_time(last, 6 * HOUR, None, UTC, earlier) > earlier


def test_retries_wait_15_minutes_then_an_hour_then_the_schedule() -> None:
    """The danger: a failing run hammering the disk every minute, or giving up for a day."""
    last, failed = datetime(2026, 12, 1, tzinfo=UTC), datetime(2026, 12, 2, tzinfo=UTC)
    attempt = Attempt(failed, "failed", "failed")

    def due(failures: int, every: timedelta = DAY) -> datetime:
        return due_time(last, every, None, UTC, failed, attempt, failures)

    assert due(1) == failed + timedelta(minutes=15)
    assert due(2) == failed + HOUR
    assert due(3) == failed + DAY
    assert due(4, every=HOUR) == failed + HOUR
    missing = Attempt(failed, "failed", "folder-missing")
    assert due_time(last, DAY, None, UTC, failed, missing, 9) == failed + timedelta(minutes=15)


def test_an_unchanged_room_waits_a_full_interval_and_other_skips_do_not() -> None:
    last, skipped = datetime(2026, 12, 1, tzinfo=UTC), datetime(2026, 12, 2, tzinfo=UTC)
    unchanged = Attempt(skipped, "skipped", "unchanged")
    assert due_time(last, DAY, None, UTC, skipped, unchanged) == skipped + DAY
    cancelled = Attempt(skipped, "skipped", "cancelled")
    assert due_time(last, DAY, None, UTC, skipped, cancelled) == last + DAY
    made = Attempt(last, "made", "made")
    assert due_time(last, DAY, None, UTC, skipped, made) == last + DAY


def test_every_and_at_are_read_as_the_config_writes_them() -> None:
    assert parse_every("6h") == 6 * HOUR
    assert parse_every("7d") == 7 * DAY
    assert parse_at("03:30") == time(3, 30)
    assert parse_at(None) is None
    assert next_due(datetime(2026, 1, 1, tzinfo=UTC), 30 * HOUR, time(3, 30), datetime(
        2026, 1, 1, tzinfo=UTC), UTC) == datetime(2026, 1, 2, 6, tzinfo=UTC)  # fmt: skip


def test_the_local_zone_is_tz_then_etc_localtime_then_the_current_offset(tmp_path: Path) -> None:
    missing = tmp_path / "localtime"
    named = local_zone({"TZ": "UTC"}, missing)
    try:
        assert named == ZoneInfo("UTC")
    except ZoneInfoNotFoundError:  # Windows without tzdata reads no key: the current offset.
        assert named.utcoffset(datetime.now()) is not None
    fallback = local_zone({"TZ": "Not/AZone"}, missing)
    assert fallback.utcoffset(datetime.now()) is not None
    missing.write_bytes(b"not a zone file")
    assert local_zone({}, missing).utcoffset(datetime.now()) is not None


@pytest.mark.parametrize(("built", "system"), [(TORONTO, "America/Toronto"),
                                               (LONDON, "Europe/London")])  # fmt: skip
def test_the_rule_built_zones_match_the_systems_own(built: tzinfo, system: str) -> None:
    try:
        real = ZoneInfo(system)
    except Exception:
        pytest.skip("this system has no time zone database")
    start = datetime(2026, 1, 1, tzinfo=UTC)
    for hour in range(0, 3 * 366 * 24, 7):
        moment = start + timedelta(hours=hour)
        assert moment.astimezone(built).utcoffset() == moment.astimezone(real).utcoffset()
