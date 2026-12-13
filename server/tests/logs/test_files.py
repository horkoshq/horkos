"""The log files: owner-only, rotated by size without renames, while a reader holds one open."""

import json
import logging
import os
import stat
import sys
from datetime import timedelta
from pathlib import Path

import pytest

from horkos.logs.files import SegmentFiles, make_folder
from horkos.logs.prune import NAME, Caps, segments
from horkos.logs.reader import Tally, read_all, read_segment
from tests.log_kit import T0, record

POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes and links")
BIG = Caps(10_000_000, 100_000_000, timedelta(days=14))


def logged(line: dict[str, object]) -> logging.LogRecord:
    found = logging.LogRecord("horkos.server", logging.INFO, __file__, 1, "", (), None)
    found.horkos = line
    return found


def writer(folder: Path, caps: Caps = BIG, *, prune: bool = True) -> SegmentFiles:
    return SegmentFiles(folder, caps, lambda: T0, prune=prune)


def header() -> dict[str, object]:
    return record("server.starting", "Starting Horkos.", fields={"version": "0.1.0"})


def test_one_segment_per_process_named_by_start_and_pid(tmp_path: Path) -> None:
    files = writer(tmp_path / "logs")
    files.emit(logged(header()))
    files.emit(logged(record()))
    files.close()
    (path,) = segments(tmp_path / "logs")
    match = NAME.fullmatch(path.name)
    assert match is not None
    assert (match[1], match[2]) == ("2026-12-13T09-30-00.000000Z", str(os.getpid()))
    lines = path.read_text(encoding="utf-8").splitlines()
    assert [json.loads(each)["event"] for each in lines] == ["server.starting", "server.listening"]
    assert files.path == path


@POSIX_ONLY
def test_the_folder_and_files_are_owner_only(tmp_path: Path) -> None:
    folder = tmp_path / "logs"
    folder.mkdir(mode=0o755)
    files = writer(folder)
    files.emit(logged(record()))
    files.close()
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert stat.S_IMODE(segments(folder)[0].stat().st_mode) == 0o600
    assert make_folder(folder) == folder


def test_a_full_segment_starts_a_new_one_with_the_header_again(tmp_path: Path) -> None:
    folder = tmp_path / "logs"
    files = writer(folder, Caps(600, 100_000_000, timedelta(days=14)))
    files.emit(logged(header()))
    for index in range(6):
        files.emit(logged(record(message=f"Record {index}: {'x' * 150}")))
    files.close()
    found = segments(folder)
    assert len(found) >= 3  # Same clock each time: each name a microsecond later.
    names = [NAME.fullmatch(each.name) for each in found]
    assert [match[1] for match in names if match][1] == "2026-12-13T09-30-00.000001Z"
    for path in found[1:]:
        first = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
        assert (first["event"], first["fields"]["repeated"]) == ("server.starting", True)
    events = [line["event"] for line in read_all(folder, Tally())]
    assert events.count("server.starting") == 1  # The copies aren't read twice.
    assert len(events) == 7


def test_rotation_and_deletion_while_a_reader_holds_a_file_open(tmp_path: Path) -> None:
    """The writer never renames, so a reader holding the file never stops it, on Windows too.
    Deleting a held file fails on Windows: it's skipped, and deleted at a later rotation."""
    folder = tmp_path / "logs"
    caps = Caps(400, 1000, timedelta(days=14))
    ticks = iter(range(10_000))
    files = SegmentFiles(folder, caps, lambda: T0 + timedelta(seconds=next(ticks)))
    files.emit(logged(header()))
    first = files.path
    assert first is not None
    with first.open("rb") as held:  # As `horkos logs --follow` or an editor holds it.
        for index in range(12):
            files.emit(logged(record(message=f"Record {index}: {'x' * 150}")))
        assert held.read().startswith(b'{"time"')
        still_there = first.exists()
    assert len(segments(folder)) >= 2
    assert files.path != first
    if sys.platform == "win32":
        assert still_there  # Held open: DeleteFile failed, and the writer went on.
    files.emit(logged(record(message="After the reader let go: " + "x" * 300)))
    files.close()
    assert not first.exists()  # Over the cap: deleted once nobody held it.
    assert sum(each.stat().st_size for each in segments(folder)) <= 1000 + 800


@POSIX_ONLY
def test_a_segment_deleted_under_the_writer_is_started_again(tmp_path: Path) -> None:
    folder = tmp_path / "logs"
    files = writer(folder)
    files.emit(logged(record()))
    assert files.path is not None
    files.path.unlink()
    files.emit(logged(record(message="After the delete.")))
    files.close()
    assert [line["message"] for line in read_all(folder, Tally())] == ["After the delete."]


def test_a_command_never_deletes(tmp_path: Path) -> None:
    folder = tmp_path / "logs"
    old = folder / "horkos-2020-01-01T00-00-00.000000Z-1.jsonl"
    folder.mkdir()
    old.write_text("{}\n", encoding="utf-8")
    os.utime(old, (0, 0))
    files = writer(folder, prune=False)
    files.emit(logged(record()))
    files.close()
    assert old.exists()


def test_a_failed_write_raises_in_the_tests_and_is_dropped_outside(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = writer(tmp_path / "logs")

    def full(fd: int, data: bytes) -> int:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "write", full)
    with pytest.raises(OSError, match="No space"):
        files.emit(logged(record()))
    monkeypatch.delenv("HORKOS_LOG_STRICT")
    files.emit(logged(record()))  # Dropped: logging never stops the server.
    files.close()
    files.close()  # Twice is fine.


def test_a_partial_last_line_is_left_for_the_next_read(tmp_path: Path) -> None:
    path = tmp_path / "horkos-2026-12-13T09-30-00.000000Z-1.jsonl"
    whole = json.dumps(record()) + "\n"
    path.write_bytes(whole.encode() + b'{"time": "2026-12')
    tally = Tally()
    lines, end = read_segment(path, tally)
    assert (len(lines), end, tally.skipped) == (1, len(whole), 0)
