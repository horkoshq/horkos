"""Pruning: past the age limit by a faked clock, then oldest first while over the size cap."""

import os
from datetime import timedelta
from pathlib import Path

import pytest

from horkos.logs.prune import Caps, prune, segments
from tests.log_kit import T0

DAY = 86_400


def segment(folder: Path, name: str, size: int, age_days: float) -> Path:
    path = folder / f"horkos-{name}.jsonl"
    path.write_bytes(b"x" * size)
    when = T0.timestamp() - age_days * DAY
    os.utime(path, (when, when))
    return path


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "notes.txt").write_text("not a segment", encoding="utf-8")
    return tmp_path


def test_segments_are_oldest_first_and_only_segments(folder: Path) -> None:
    b = segment(folder, "2026-12-02T00-00-00.000000Z-7", 1, 0)
    a = segment(folder, "2026-12-01T00-00-00.000000Z-9", 1, 0)
    assert segments(folder) == [a, b]


def test_past_the_age_limit_goes_except_the_current_one(folder: Path) -> None:
    old = segment(folder, "2026-11-01T00-00-00.000000Z-1", 10, 20)
    current = segment(folder, "2026-11-02T00-00-00.000000Z-2", 10, 30)
    fresh = segment(folder, "2026-12-12T00-00-00.000000Z-1", 10, 1)
    deleted = prune(folder, Caps(100, 1000, timedelta(days=14)), T0, current)
    assert deleted == [old]
    assert segments(folder) == [current, fresh]


def test_over_the_size_cap_the_oldest_go_first(folder: Path) -> None:
    first = segment(folder, "2026-12-10T00-00-00.000000Z-1", 400, 3)
    second = segment(folder, "2026-12-11T00-00-00.000000Z-1", 400, 2)
    third = segment(folder, "2026-12-12T00-00-00.000000Z-1", 400, 1)
    current = segment(folder, "2026-12-13T00-00-00.000000Z-1", 0, 0)
    deleted = prune(folder, Caps(500, 500, timedelta(days=14)), T0, current)
    assert deleted == [first, second]
    assert segments(folder) == [third, current]


def test_each_processs_newest_segment_is_spared(folder: Path) -> None:
    """Another process may still be writing its newest segment: only its older ones go."""
    theirs_old = segment(folder, "2026-12-10T00-00-00.000000Z-5", 400, 3)
    theirs_new = segment(folder, "2026-12-11T00-00-00.000000Z-5", 400, 2)
    mine = segment(folder, "2026-12-12T00-00-00.000000Z-1", 400, 1)
    deleted = prune(folder, Caps(100, 100, timedelta(days=14)), T0, mine)
    assert deleted == [theirs_old]
    assert segments(folder) == [theirs_new, mine]


def test_a_file_that_cant_be_deleted_is_skipped(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As Windows refuses to delete a file a reader holds open."""
    held = segment(folder, "2026-11-01T00-00-00.000000Z-1", 10, 20)
    current = segment(folder, "2026-12-13T00-00-00.000000Z-2", 10, 0)

    def refuse(self: Path, missing_ok: bool = False) -> None:
        raise PermissionError(32, "The process cannot access the file")

    monkeypatch.setattr(Path, "unlink", refuse)
    assert prune(folder, Caps(1, 1, timedelta(days=14)), T0, current) == []
    assert held.exists()
