"""refusal.py: the exact words of the refusal, for a server, a command and an unreadable holder."""

import socket
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from horkos.state import Holder, StateLocked
from horkos.state.refusal import ago, refusal

HOST = socket.gethostname()
STARTED = datetime(2026, 12, 12, 21, 2, tzinfo=UTC)
NOW = STARTED + timedelta(minutes=12, seconds=30)
FIX_SERVER = (
    "stop that server (horkos stop, or Ctrl+C in its terminal), or point this one at another "
    "state folder with paths.state or --ledger."
)


def server(*listening: str, host: str = HOST) -> Holder:
    return Holder("server", 48213, STARTED, "0.1.0", host, listening)


def test_a_server_listening() -> None:
    assert refusal(server("http://127.0.0.1:8787"), NOW) == (
        "Another Horkos server is already using this state folder.",
        "Process 48213 started at 21:02 (12 minutes ago), Horkos 0.1.0, listening on "
        "http://127.0.0.1:8787.",
        FIX_SERVER,
    )


def test_a_server_on_two_listeners_still_starting_and_on_another_host() -> None:
    both = refusal(server("/run/horkos.sock", "http://127.0.0.1:8787"), NOW)[1]
    assert both.endswith("listening on /run/horkos.sock and http://127.0.0.1:8787.")
    assert refusal(server(), NOW)[1].endswith("Horkos 0.1.0, starting.")
    assert refusal(server(host="build-box"), NOW)[1].startswith(
        "Process 48213 on build-box started at 21:02"
    )


def test_a_command() -> None:
    holder = Holder("ledger migrate", 5120, STARTED, "0.1.0", HOST)
    assert refusal(holder, NOW) == (
        "The command horkos ledger migrate is already using this state folder.",
        "Process 5120 started at 21:02 (12 minutes ago), Horkos 0.1.0.",
        "wait for it to finish, or point this one at another state folder with paths.state or "
        "--ledger.",
    )


def test_an_unreadable_holder() -> None:
    assert refusal(None, NOW) == (
        "Another process has locked this state folder.",
        "",
        "stop the Horkos server or command using it, or point this one at another state folder "
        "with paths.state or --ledger.",
    )


def test_the_start_is_shown_in_the_local_zone_with_its_date_when_not_today() -> None:
    paris = timezone(timedelta(hours=1))
    assert "started at 22:02 (12 minutes ago)" in refusal(server(), NOW.astimezone(paris))[1]
    later = NOW + timedelta(days=2)
    assert "started on 2026-12-12 21:02 (2 days ago)" in refusal(server(), later)[1]


@pytest.mark.parametrize(
    ("seconds", "words"),
    [
        (-30, "just now"),  # a clock that moved back
        (59, "just now"),
        (60, "1 minute ago"),
        (12 * 60 + 59, "12 minutes ago"),
        (3600, "1 hour ago"),
        (5 * 3600, "5 hours ago"),
        (86400, "1 day ago"),
        (3 * 86400 + 7, "3 days ago"),
    ],
)
def test_ago(seconds: int, words: str) -> None:
    assert ago(timedelta(seconds=seconds)) == words


def test_state_locked_carries_the_words_and_the_holder(tmp_path: Path) -> None:
    holder = server("http://127.0.0.1:8787")
    locked = StateLocked(tmp_path, holder, NOW)
    assert (locked.folder, locked.holder) == (tmp_path, holder)
    assert (locked.what, locked.detail, locked.fix) == refusal(holder, NOW)
    assert str(locked) == locked.what
    assert locked.holder_data() == holder.data()
    unknown = StateLocked(tmp_path, None)
    assert unknown.holder_data() is None
    assert unknown.what == "Another process has locked this state folder."
