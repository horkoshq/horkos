"""The reader: segments merged in time order, partial lines skipped, an error's timeline, follow."""

import json
from pathlib import Path

from horkos.logs import reader
from horkos.logs.reader import Follower, Tally, follow, parse, read_all
from horkos.logs.timeline import LAST, SAME_CONTEXT, SAME_PROCESS, find_error, timeline
from tests.log_kit import record, write_segment

ERROR = {"code": "internal.unexpected", "id": "7f3a2c1b"}


def test_segments_of_every_process_merge_in_time_order(tmp_path: Path) -> None:
    write_segment(tmp_path, [record(message="a", at=0), record(message="c", at=2)], pid=1)
    write_segment(tmp_path, [record(message="b", at=1), record(message="d", at=3)], pid=2, at=1)
    assert [line["message"] for line in read_all(tmp_path, Tally())] == ["a", "b", "c", "d"]


def test_lines_that_arent_records_are_skipped_and_counted(tmp_path: Path) -> None:
    tally = Tally()
    assert parse("not json", tally) is None
    assert parse("[1, 2]", tally) is None
    assert parse('{"time": "2026-12-13T09:30:00+00:00"}', tally) is None
    assert tally.skipped == 3
    repeated = record("server.starting", fields={"repeated": True})
    assert parse(json.dumps(repeated), tally) is None
    assert tally.skipped == 3  # A copy of the header isn't a broken line.
    path = write_segment(tmp_path, [record(message="kept")])
    with path.open("ab") as file:
        file.write(b"{broken\n\xff\xfe\n")
    assert [line["message"] for line in read_all(tmp_path, tally)] == ["kept"]
    assert tally.skipped == 5


def test_a_segment_gone_since_it_was_listed_reads_as_empty(tmp_path: Path) -> None:
    missing = tmp_path / "horkos-2026-12-13T09-30-00.000000Z-1.jsonl"
    assert reader.read_segment(missing, Tally(), 40) == ([], 40)


def test_a_deleted_segment_reads_as_empty(tmp_path: Path) -> None:
    path = write_segment(tmp_path, [record()])
    follower = Follower(tmp_path)
    path.unlink()
    assert follower.poll() == []
    assert follower.offsets == {}


def test_the_timeline_is_what_shares_the_context_in_the_two_minutes_before(tmp_path: Path) -> None:
    mine, other = {"request_id": "r1"}, {"request_id": "r2"}
    write_segment(tmp_path, [
        record("request.started", "too early", at=-200, context=mine),
        record("request.started", "started", at=-60, context=mine),
        record("request.started", "another request", at=-30, context=other),
        record("ledger.migrated", "same process, no context", at=-20),
        record("request.failed", "Boom.", at=0, level="error", context=mine, error=ERROR),
        record("request.completed", "after", at=1, context=mine),
    ])  # fmt: skip
    found, before, how = find_error(read_all(tmp_path, Tally()), "7f3a2c1b")
    assert how == SAME_CONTEXT
    assert found is not None
    assert found["message"] == "Boom."
    assert [line["message"] for line in before] == ["started"]
    assert find_error(read_all(tmp_path, Tally()), "00000000") == (None, [], SAME_CONTEXT)


def test_without_shared_context_the_timeline_is_the_process(tmp_path: Path) -> None:
    error = record("process.crashed", "Crash.", at=0, level="critical", pid=7, error=ERROR)
    before = [record(message="mine", at=-5, pid=7), record(message="theirs", at=-4, pid=8)]
    lines, how = timeline(error, before)
    assert ([line["message"] for line in lines], how) == (["mine"], SAME_PROCESS)
    failed = record("request.failed", "Boom.", pid=7, context={"request_id": "r9"}, error=ERROR)
    assert timeline(failed, before)[1] == SAME_PROCESS  # Nothing else names the request.
    busy = [record(message=f"healthz {n}", at=-60 + n, pid=7) for n in range(25)]
    lines, how = timeline(failed, busy)
    assert [line["message"] for line in lines] == [f"healthz {n}" for n in range(5, 25)]
    assert how == f"{SAME_PROCESS}, the last {LAST} of 25"


def test_follow_prints_new_lines_and_new_segments(tmp_path: Path) -> None:
    first = write_segment(tmp_path, [record(message="old")])
    follower = Follower(tmp_path)
    follower.skip_existing()
    with first.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record(message="new", at=1)) + "\n" + '{"time": "2026-')
    assert [line["message"] for line in follower.poll()] == ["new"]
    with first.open("a", encoding="utf-8") as file:
        file.write('12-13T09:30:02+00:00", "level": "info", "event": "x.y", "message": "rest"}\n')
    write_segment(tmp_path, [record(message="rotated", at=3)], at=3)  # A new segment appears.
    shown: list[str] = []
    polls = iter([True, False])
    follow(follower, lambda line: shown.append(str(line["message"])), every=0,
           keep_going=lambda: next(polls))  # fmt: skip
    assert shown == ["rest", "rotated"]
    assert follower.tally.skipped == 0
