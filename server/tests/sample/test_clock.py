"""The fake clock."""

from datetime import UTC, datetime

from horkos.sample.clock import START, STEP, Clock, git_date


def test_git_date_is_git_s_internal_format_in_utc() -> None:
    assert git_date(START) == "@1767603600 +0000"
    assert datetime(2026, 1, 5, 9, 0, tzinfo=UTC) == START


def test_the_clock_gives_its_time_then_moves_one_step() -> None:
    clock = Clock()
    assert [clock.next(), clock.next()] == [git_date(START), git_date(START + STEP)]
    assert clock.now == START + 2 * STEP


def test_a_clock_after_a_date_starts_one_step_later() -> None:
    assert Clock.after(1767603600).next() == git_date(START + STEP)
