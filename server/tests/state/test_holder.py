"""holder.py: server.json written atomically and owner-only, and read tolerantly."""

import json
import os
import socket
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from horkos import __version__
from horkos.state import Holder, read_holder
from horkos.state.holder import HOLDER_NAME, parse_holder, remove_holder, write_holder

STARTED = datetime(2026, 12, 12, 21, 2, 3, tzinfo=UTC)
HOLDER = Holder("server", 48213, STARTED, "0.1.0", "acme-laptop", ("http://127.0.0.1:8787",))
DATA = {
    "purpose": "server",
    "pid": 48213,
    "started": "2026-12-12T21:02:03Z",
    "version": "0.1.0",
    "host": "acme-laptop",
    "listening": ["http://127.0.0.1:8787"],
}


def test_holder_now_is_this_process_on_this_host() -> None:
    holder = Holder.now("ledger migrate")
    assert (holder.purpose, holder.pid, holder.version, holder.host, holder.listening) == (
        "ledger migrate",
        os.getpid(),
        __version__,
        socket.gethostname(),
        (),
    )
    assert holder.started.tzinfo is UTC
    assert holder.started.microsecond == 0


def test_the_fields_server_json_holds() -> None:
    assert HOLDER.data() == DATA


def test_a_windows_server_names_its_stop_event(tmp_path: Path) -> None:
    """stop_event is written only when there is one, and read back."""
    named = Holder("server", 48213, STARTED, "0.1.0", "acme-laptop", (), "Local\\horkos-stop-48213")
    assert named.data()["stop_event"] == "Local\\horkos-stop-48213"
    write_holder(tmp_path, named)
    assert read_holder(tmp_path) == named


def test_write_then_read_gives_the_same_holder(tmp_path: Path) -> None:
    write_holder(tmp_path, HOLDER)
    assert read_holder(tmp_path) == HOLDER
    assert json.loads((tmp_path / HOLDER_NAME).read_text(encoding="utf-8")) == DATA


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")
def test_server_json_is_owner_only(tmp_path: Path) -> None:
    write_holder(tmp_path, HOLDER)
    assert oct((tmp_path / HOLDER_NAME).stat().st_mode & 0o777) == "0o600"


def test_the_write_is_atomic_and_leaves_no_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A rewrite replaces the file whole: a reader sees the old one or the new one, never half."""
    write_holder(tmp_path, HOLDER)
    seen: list[Holder | None] = []
    real = os.replace

    def replace_watched(source: str, target: Path) -> None:
        seen.append(read_holder(tmp_path))  # The new text is written, not yet in place.
        real(source, target)

    monkeypatch.setattr("os.replace", replace_watched)
    write_holder(tmp_path, Holder("ledger migrate", 7, STARTED, "0.1.0", "acme-laptop"))
    assert seen == [HOLDER]
    assert read_holder(tmp_path) == Holder("ledger migrate", 7, STARTED, "0.1.0", "acme-laptop")
    assert sorted(each.name for each in tmp_path.iterdir()) == [HOLDER_NAME]


def test_a_failed_write_removes_its_temporary_file_and_keeps_the_old_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_holder(tmp_path, HOLDER)

    def full(source: str, target: Path) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("os.replace", full)
    with pytest.raises(OSError, match="No space"):
        write_holder(tmp_path, Holder("server", 9, STARTED, "0.1.0", "acme-laptop"))
    assert sorted(each.name for each in tmp_path.iterdir()) == [HOLDER_NAME]
    assert read_holder(tmp_path) == HOLDER


def test_listen_addresses_are_updated_in_place(tmp_path: Path) -> None:
    starting = Holder("server", 1, STARTED, "0.1.0", "acme-laptop")
    write_holder(tmp_path, starting)
    write_holder(tmp_path, Holder("server", 1, STARTED, "0.1.0", "acme-laptop", ("/run/a.sock",)))
    assert read_holder(tmp_path) == Holder(
        "server", 1, STARTED, "0.1.0", "acme-laptop", ("/run/a.sock",)
    )
    assert sorted(each.name for each in tmp_path.iterdir()) == [HOLDER_NAME]


def test_a_missing_file_reads_as_none(tmp_path: Path) -> None:
    assert read_holder(tmp_path) is None
    assert read_holder(tmp_path / "no such folder") is None


@pytest.mark.parametrize(
    "text",
    [
        "",
        json.dumps(DATA)[:40],  # partial: a write cut off, by something other than Horkos
        "{not json",
        "\xff\xfe binary",
        "[" * 5000 + "]" * 5000,  # nested deeper than the parser goes
    ],
)
def test_a_partial_or_malformed_file_reads_as_none(tmp_path: Path, text: str) -> None:
    (tmp_path / HOLDER_NAME).write_text(text, encoding="utf-8", errors="surrogateescape")
    assert read_holder(tmp_path) is None


@pytest.mark.parametrize(
    "changes",
    [
        {"purpose": None},
        {"pid": "48213"},
        {"pid": True},
        {"started": "yesterday"},
        {"started": "2026-12-12T21:02:03"},  # no time zone
        {"version": 1},
        {"host": ["acme"]},
        {"listening": "http://127.0.0.1:8787"},
        {"listening": [8787]},
        {"stop_event": 1},
    ],
)
def test_a_foreign_object_reads_as_none(tmp_path: Path, changes: dict[str, object]) -> None:
    (tmp_path / HOLDER_NAME).write_text(json.dumps(DATA | changes), encoding="utf-8")
    assert read_holder(tmp_path) is None


@pytest.mark.parametrize("data", [[DATA], "server", 48213, None, {"name": "acme"}])
def test_json_that_isnt_a_holder_parses_as_none(data: object) -> None:
    assert parse_holder(data) is None


def test_a_start_time_in_another_zone_is_kept_in_utc() -> None:
    holder = parse_holder(DATA | {"started": "2026-12-12T22:02:03+01:00"})
    assert holder is not None
    assert holder.started == STARTED
    assert holder.started.tzinfo is UTC


def test_remove_holder_removes_the_file_and_never_fails(tmp_path: Path) -> None:
    write_holder(tmp_path, HOLDER)
    remove_holder(tmp_path)
    remove_holder(tmp_path)
    assert list(tmp_path.iterdir()) == []
