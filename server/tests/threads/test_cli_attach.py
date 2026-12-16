"""horkos post --file against a live room: every file checked, then uploaded, then one post, so a
message never carries some of the files asked for, and a failure posts nothing."""

import json
import os
import sys
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.client import ClientError, RoomClient
from horkos.rooms import Create
from horkos.server.context import CONTEXT
from tests.access.live import Live, live_room
from tests.server.file_kit import PNG

runner = CliRunner()
POSIX_NOT_ROOT = sys.platform != "win32" and os.geteuid() != 0


async def no_request(*args: object, **kwargs: object) -> None:
    raise AssertionError("a request was sent")


@pytest.fixture
def live(tmp_path: Path) -> Generator[Live]:
    with live_room(tmp_path / "room") as room:
        room.app[CONTEXT].rooms.handle(Create(by="dana", via="token"))
        yield room


def horkos(live: Live, *args: str) -> tuple[int, str, str]:
    result = runner.invoke(app, ["--color=never", "post", *args, "--config", str(live.config)])
    return result.exit_code, result.stdout, result.stderr


def made(folder: Path, name: str, data: bytes) -> str:
    (folder / name).write_bytes(data)
    return str(folder / name)


def events(live: Live, kind: str) -> list[Any]:
    return [e for e in live.app[CONTEXT].ledger.reader.page().events if e.type == kind]


def test_two_files_then_one_post_in_order(live: Live, tmp_path: Path) -> None:
    """The danger: a message missing a file, holding them out of order, or a result line that
    doesn't say which files went with it."""
    shot, trace = made(tmp_path, "shot.png", PNG), made(tmp_path, "trace.txt", b"retry failed\n")
    code, out, _ = horkos(live, "--file", shot, "--file", trace, "The retry path fails here.")
    (first, second) = events(live, "file.uploaded")[::-1]
    (message,) = events(live, "message.posted")
    assert code == 0
    assert message.payload["files"] == [first.seq, second.seq]
    assert out.startswith(f"Posted M-{message.seq} to R-1/main with 2 files: F-{first.seq} "
                          f"shot.png, F-{second.seq} trace.txt. Run horkos read")  # fmt: skip
    document = json.loads(horkos(live, "--file", shot, "Again", "--json")[1])
    assert [each["name"] for each in document["message"]["files"]] == ["shot.png"]


@pytest.mark.parametrize("case", ["missing", "folder", "unreadable"])
def test_a_path_that_isnt_a_readable_file_sends_nothing(
    live: Live, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """The danger: a post that uploads some files before finding one it can't send."""
    if case == "unreadable" and not POSIX_NOT_ROOT:
        pytest.skip("modes come from ACLs on Windows, and root reads anything")
    good = made(tmp_path, "good.txt", b"fine\n")
    bad = tmp_path / "bad.txt"
    if case == "folder":
        bad.mkdir()
    elif case == "unreadable":
        bad.write_bytes(b"secret\n")
        bad.chmod(0)
    monkeypatch.setattr(RoomClient, "_exchange", no_request)
    code, _, err = horkos(live, "--file", good, "--file", str(bad), "Hello")
    assert code == 2
    assert "bad.txt" in err
    assert events(live, "file.uploaded") == []


def test_over_the_limits_is_refused_before_any_upload(
    live: Live, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The danger: uploading files the post will then refuse, when the config says so first."""
    document = json.loads(live.config.read_text(encoding="utf-8"))
    document |= {"messages": {"max_files": 1}, "files": {"max_bytes": 1024}}
    live.config.write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(RoomClient, "_exchange", no_request)
    a, b = made(tmp_path, "a.txt", b"a\n"), made(tmp_path, "b.txt", b"b\n")
    code, _, err = horkos(live, "--file", a, "--file", b, "Two")
    assert (code, err.splitlines()[-1]) == (4, "code: messages.too-many-files")
    code, _, err = horkos(live, "--file", made(tmp_path, "big.txt", b"x" * 1025), "Big")
    assert code == 1
    assert err.splitlines()[0] == ("error: big.txt: The file is larger than files.max_bytes, "
                                   "0.001 MiB (1024 bytes).")  # fmt: skip


def test_a_refused_upload_posts_nothing_and_keeps_the_ones_before(
    live: Live, tmp_path: Path
) -> None:
    """The danger: a message posted without a file it was meant to carry, or a failure that
    doesn't say which file failed and what's left of the others."""
    shot = made(tmp_path, "shot.png", PNG)
    tool = made(tmp_path, "tool.txt", b"\x7fELF" + b"\0" * 60)
    code, _, err = horkos(live, "--file", shot, "--file", tool, "Look")
    (kept,) = events(live, "file.uploaded")
    assert code == 1
    assert err.splitlines()[0] == "error: tool.txt: The file looks like a program."
    assert err.splitlines()[1].endswith(" The files uploaded before it stay in the room's files; "
                                        "post again to attach them.")  # fmt: skip
    assert events(live, "message.posted") == []
    listed = runner.invoke(app, ["files", "--json", "--config", str(live.config)]).stdout
    assert [each["seq"] for each in json.loads(listed)["files"]] == [kept.seq]


def test_a_lost_connection_is_retried_once_and_records_the_file_once(
    live: Live, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The danger: an upload that landed but whose answer was lost, sent again as a new file."""
    upload, lost = RoomClient.upload, list[Any]()

    async def lose_first(self: RoomClient, *args: Any) -> Any:
        reply = await upload(self, *args)
        if not lost:
            lost.append(reply)
            raise ClientError("Can't reach the server.", "try again.", code="client.cant-connect")
        return reply

    monkeypatch.setattr(RoomClient, "upload", lose_first)
    code, out, _ = horkos(live, "--file", made(tmp_path, "shot.png", PNG), "Once")
    (record,) = events(live, "file.uploaded")
    assert (code, len(lost)) == (0, 1)
    assert f"with 1 file: F-{record.seq} shot.png." in out
    assert events(live, "message.posted")[0].payload["files"] == [record.seq]
