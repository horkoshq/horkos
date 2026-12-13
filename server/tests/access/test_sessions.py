"""sessions.py: sign-in codes and browser sessions, on a fake clock, and constant-time compares."""

import hmac
from pathlib import Path

import pytest

from horkos.access import Sessions, digest, new_access_token, read_token
from horkos.access import sessions as module
from tests.log_kit import Logs


class Clock:
    """A monotonic clock the test moves by hand."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


def made(clock: Clock, idle_hours: int = 12, folder: Path | None = None) -> tuple[Sessions, str]:
    token = new_access_token()
    return Sessions(token, idle_hours=idle_hours, folder=folder, clock=clock), token


def test_the_token_is_accepted_and_nothing_else(clock: Clock) -> None:
    sessions, token = made(clock)
    assert sessions.check(token).kind == "token"
    assert sessions.check(token).label == "token"
    assert sessions.check(new_access_token()).kind == "unknown"
    assert not sessions.check("").accepted


def test_a_sign_in_code_works_once(clock: Clock, logs: Logs) -> None:
    """A replayed link must not make a second session."""
    sessions, _ = made(clock)
    code = sessions.issue_code()
    session = sessions.start_session(code)
    assert session is not None
    assert session.startswith("horkos_session_")
    assert sessions.start_session(code) is None
    verdict = sessions.check(session)
    assert (verdict.kind, verdict.label) == ("session", f"session:{verdict.key.hex()[:8]}")
    assert logs.one("auth.session_started")["fields"] == {"session": verdict.label}
    assert code not in logs.text
    assert session not in logs.text


def test_a_code_expires_after_60_seconds(clock: Clock) -> None:
    """A link left in a terminal's scrollback is useless a minute later."""
    sessions, _ = made(clock)
    code = sessions.issue_code()
    clock.now += 60.5
    assert sessions.start_session(code) is None
    fresh = sessions.issue_code()
    clock.now += 59
    assert sessions.start_session(fresh) is not None


def test_a_wrong_code_spends_nothing_else(clock: Clock) -> None:
    """Guessing can't burn the operator's real link."""
    sessions, token = made(clock)
    code = sessions.issue_code()
    assert sessions.start_session("horkos_code_" + "A" * 22) is None
    assert sessions.start_session(token) is None
    assert sessions.start_session(code) is not None


def test_a_session_ends_when_idle(clock: Clock, logs: Logs) -> None:
    """A tab left open on a shared machine stops working after server.session_idle_hours."""
    sessions, _ = made(clock, idle_hours=2)
    session = sessions.start_session(sessions.issue_code())
    assert session is not None
    clock.now += 2 * 3600 - 1
    assert sessions.check(session).accepted  # Use moves the deadline.
    clock.now += 2 * 3600 + 1
    assert sessions.check(session).kind == "expired"
    assert len(sessions) == 0
    assert logs.one("auth.session_ended")["fields"] == {"session": sessions_label(session),
                                                         "reason": "idle"}  # fmt: skip


def sessions_label(session: str) -> str:
    return f"session:{digest(session).hex()[:8]}"


def test_sign_out_ends_one_session(clock: Clock) -> None:
    sessions, _ = made(clock)
    one = sessions.start_session(sessions.issue_code())
    two = sessions.start_session(sessions.issue_code())
    assert one is not None
    assert two is not None
    sessions.end_session(sessions.check(one).key)
    assert sessions.check(one).kind == "unknown"
    assert sessions.check(two).accepted
    assert len(sessions) == 1


def test_rotate_ends_every_session_and_the_old_token_at_once(
    clock: Clock, tmp_path: Path, logs: Logs
) -> None:
    """A leaked token, and every session made with it, stop working the moment you rotate."""
    sessions, old = made(clock, folder=tmp_path)
    session = sessions.start_session(sessions.issue_code())
    code = sessions.issue_code()
    assert session is not None
    assert sessions.rotate() == 1
    new = read_token(tmp_path)
    assert new != old
    assert sessions.check(old).kind == "unknown"
    assert sessions.check(session).kind == "unknown"
    assert sessions.check(new).kind == "token"
    assert sessions.start_session(code) is None
    assert logs.one("auth.token_rotated")["fields"] == {"sessions_ended": 1}
    assert old not in logs.text
    assert new not in logs.text


def test_every_comparison_goes_through_compare_digest(
    clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A plain == would stop at the first different byte, and its timing would leak the value.
    The test asserts the call, not timing: equal-length digests, compared in constant time."""
    sessions, token = made(clock)
    session = sessions.start_session(sessions.issue_code())
    assert session is not None
    seen: list[tuple[int, int]] = []
    real = hmac.compare_digest

    def spy(a: bytes, b: bytes) -> bool:
        seen.append((len(a), len(b)))
        return real(a, b)

    monkeypatch.setattr(module.hmac, "compare_digest", spy)
    assert sessions.check(token).accepted
    assert sessions.check(session).accepted
    assert not sessions.check("horkos_session_guess").accepted
    assert seen
    assert set(seen) == {(32, 32)}


def test_only_so_many_expired_sessions_are_remembered(clock: Clock) -> None:
    sessions, _ = made(clock, idle_hours=1)
    first = sessions.start_session(sessions.issue_code())
    for _ in range(module.KEEP_EXPIRED):
        sessions.start_session(sessions.issue_code())
    clock.now += 3601
    assert len(sessions) == 0
    assert first is not None
    assert sessions.check(first).kind == "unknown"


def test_end_all_spends_codes_too(clock: Clock) -> None:
    sessions, _ = made(clock)
    code = sessions.issue_code()
    assert sessions.end_all("stopped") == 0
    assert sessions.start_session(code) is None


def test_ending_a_session_twice_logs_it_once(logs: Logs) -> None:
    sessions, _ = made(Clock())
    one = sessions.start_session(sessions.issue_code())
    assert one is not None
    key = sessions.check(one).key
    sessions.end_session(key)
    sessions.end_session(key)
    assert len(logs.events("auth.session_ended")) == 1
