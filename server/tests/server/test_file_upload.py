"""POST /api/rooms/{room}/files: a file kept, retried and unchanged; each refusal of the order of
checks, those before the body refused without reading it; a short or dropped body leaving
nothing; the upload alone past the 1 MiB limit; the token; and no file name in any log."""

import asyncio
import io
import json
from collections.abc import AsyncGenerator, Callable
from pathlib import Path
from unittest import mock

import pytest
from aiohttp import StreamReader, web
from aiohttp.test_utils import make_mocked_request

from horkos.server.file_upload import upload_file
from tests.log_kit import Logs
from tests.server.file_kit import (
    FILES,
    PDF,
    PNG,
    files_of,
    head,
    headers_only,
    upload,
    uploaded,
)
from tests.server.kit import client_for
from tests.server.thread_kit import threads_app

MIB = 1024 * 1024
NAME = "Quokka-Zephyr secret plans.png"
"""A name to look for in every log record: it must be in none."""


def nothing_kept(app: web.Application) -> None:
    files = files_of(app)
    assert list(files.store.incoming.iterdir()) == []
    assert list(files.store.stored.iterdir()) == []
    assert len(files.book.records) == 0


@pytest.mark.asyncio
async def test_a_png_is_kept_with_201_and_location(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        status, answer, headers = await upload(client, "checkout bug.png", PNG)
        file = answer["file"]
        assert (status, headers["Location"]) == (201, f"/api/files/F-{file['seq']}")
        assert file == {"id": f"F-{file['seq']}", "seq": file["seq"], "room": "R-1",
                        "name": "checkout bug.png", "size": 64, "kind": "image",
                        "media_type": "image/png", "sha256": file["sha256"], "by": "dana",
                        "via": "token", "at": file["at"],
                        "content": f"/api/files/F-{file['seq']}/content"}  # fmt: skip


@pytest.mark.asyncio
async def test_a_retried_key_answers_200_with_the_same_file(tmp_path: Path) -> None:
    """The danger: a client retrying after a timeout recording the file twice."""
    async with client_for(threads_app(tmp_path)) as client:
        first = await upload(client, "a.png", PNG, **{"Idempotency-Key": "up-1"})
        again = await upload(client, "a.png", PNG, **{"Idempotency-Key": "up-1"})
        assert (first[0], again[0], again[1]) == (201, 200, first[1])


@pytest.mark.asyncio
async def test_the_same_bytes_and_name_answer_200_unchanged(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        file = await uploaded(client, "a.png", PNG)
        status, answer, _ = await upload(client, "a.png", PNG)
        assert (status, answer["file"]) == (200, file)
        assert len(files_of(client.app).book.records) == 1


@pytest.mark.asyncio
async def test_no_name_is_422(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        response = await client.post(FILES, data=PNG)
        problem = await response.json()
        assert (response.status, problem["code"]) == (422, "files.bad-name")
        assert (problem["detail"], problem["fix"]) == (
            "The upload has no name.", "send it as ?name=, such as ?name=notes.txt.")  # fmt: skip


@pytest.mark.asyncio
async def test_a_chunked_body_with_no_length_is_411(tmp_path: Path) -> None:
    async def chunks() -> AsyncGenerator[bytes]:
        yield PNG

    async with client_for(threads_app(tmp_path)) as client:
        status, problem, _ = await upload(client, "a.png", chunks())
        assert (status, problem["code"]) == (411, "files.length-required")
        nothing_kept(client.app)


@pytest.mark.asyncio
async def test_a_length_over_max_bytes_is_413_before_the_body_is_read(tmp_path: Path) -> None:
    """The danger: a huge upload costing time and disk before it's refused."""
    async with client_for(threads_app(tmp_path)) as client:
        status, problem = await headers_only(client, FILES + "?name=big.png", 30 * MIB)
        assert (status, problem["code"]) == (413, "files.too-large")
        nothing_kept(client.app)


@pytest.mark.asyncio
async def test_a_full_room_and_an_ended_room_refuse_before_the_body_is_read(
    tmp_path: Path,
) -> None:
    """The danger: a file read to the end, and its disk spent, for a room that can't take it."""
    sections = {"files": {"max_bytes": MIB, "room_quota_bytes": MIB}}
    async with client_for(threads_app(tmp_path, sections)) as client:
        await uploaded(client, "first.txt", b"a" * 700_000)
        status, problem = await headers_only(client, FILES + "?name=more.txt", 400_000)
        assert (status, problem["code"]) == (413, "files.room-full")
        await client.post("/api/rooms/R-1/end", json={"reason": "Done"})
        status, problem = await headers_only(client, FILES + "?name=late.txt", 10)
        assert (status, problem["code"]) == (409, "files.room-ended")
        assert list(files_of(client.app).store.incoming.iterdir()) == []


@pytest.mark.asyncio
async def test_a_retried_key_gets_its_file_after_the_room_ended(tmp_path: Path) -> None:
    """The danger: an upload that landed just before its room ended, retried after a timeout,
    told the room ended instead of getting its file; or its key carrying another file in."""
    async with client_for(threads_app(tmp_path)) as client:
        first = await upload(client, "a.png", PNG, **{"Idempotency-Key": "up-1"})
        await client.post("/api/rooms/R-1/end", json={"reason": "Done"})
        again = await upload(client, "a.png", PNG, **{"Idempotency-Key": "up-1"})
        renamed = await upload(client, "b.png", PNG, **{"Idempotency-Key": "up-1"})
        other = await upload(client, "b.pdf", PDF, **{"Idempotency-Key": "up-1"})
        assert (first[0], again[0], again[1]) == (201, 200, first[1])
        assert (renamed[0], renamed[1]["code"]) == (409, "files.key-reused")
        assert (other[0], other[1]["code"]) == (409, "files.room-ended")


@pytest.mark.asyncio
async def test_html_is_kept_as_plain_text(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        file = await uploaded(client, "page.html", b"<script>alert(1)</script>\n")
        assert (file["kind"], file["media_type"]) == ("text", "text/plain; charset=utf-8")


@pytest.mark.asyncio
async def test_a_program_is_415(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        status, problem, _ = await upload(client, "tool", b"\x7fELF\x02\x01\x01\x00" + b"\0" * 30)
        assert (status, problem["code"]) == (415, "files.format-refused")
        nothing_kept(client.app)


@pytest.mark.asyncio
async def test_a_pdf_named_png_is_422(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        status, problem, _ = await upload(client, "report.png", PDF)
        assert (status, problem["code"]) == (422, "files.name-mismatch")
        nothing_kept(client.app)


@pytest.mark.asyncio
async def test_a_body_shorter_than_its_length_is_400_and_keeps_nothing(tmp_path: Path) -> None:
    """The danger: a cut-off file kept as if whole. Over HTTP/1.1 aiohttp ends a body cut short as
    a lost connection (the next test), so the route is handed a stream that ends early."""
    app = threads_app(tmp_path)
    payload = StreamReader(mock.Mock(_reading_paused=False), 2**16, loop=asyncio.get_running_loop())
    payload.feed_data(b"a" * 500)
    payload.feed_eof()
    request = make_mocked_request("POST", FILES + "?name=notes.txt", app=app, payload=payload,
                                  headers={"Content-Length": "1000"},
                                  match_info={"room": "R-1"})  # fmt: skip
    response = await upload_file(request)
    problem = json.loads(response.text)  # type: ignore[attr-defined]
    assert (response.status, problem["code"]) == (400, "files.incomplete")
    assert problem["detail"] == "The upload ended after 500 of 1000 bytes."
    nothing_kept(app)


async def until(done: Callable[[], bool]) -> None:
    for _ in range(500):
        if done():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("waited 5 seconds")


@pytest.mark.asyncio
@pytest.mark.parametrize("cancellation", [False, True], ids=["default", "handler_cancellation"])
async def test_a_connection_dropped_mid_body_keeps_nothing(
    tmp_path: Path, cancellation: bool
) -> None:
    """The danger: half a file left in incoming/, or recorded. By default aiohttp ends the stream
    with ConnectionResetError; with handler_cancellation, it cancels the handler."""
    app = threads_app(tmp_path)
    runner = web.AppRunner(app, handler_cancellation=cancellation)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    port, incoming = runner.addresses[0][1], files_of(app).store.incoming
    try:
        _, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(head(port, FILES + "?name=notes.txt", 100_000) + b"a" * 1000)
        await writer.drain()
        await until(lambda: any(incoming.iterdir()))
        writer.close()
        await until(lambda: not any(incoming.iterdir()))
    finally:
        await runner.cleanup()
    nothing_kept(app)


@pytest.mark.asyncio
async def test_only_the_upload_takes_a_body_over_one_mebibyte(tmp_path: Path) -> None:
    """The danger: the upload's larger limit opening every route to large bodies. The app's
    client_max_size is 1 MiB too, so the upload also proves it never applies to request.content."""
    async with client_for(threads_app(tmp_path)) as client:
        status, answer, _ = await upload(client, "big.txt", io.BytesIO(b"a" * 2 * MIB))
        assert (status, answer["file"]["size"]) == (201, 2 * MIB)
        body = io.BytesIO(json.dumps({"title": "a" * 2 * MIB}).encode())
        response = await client.post("/api/rooms", data=body,
                                     headers={"Content-Type": "application/json"})  # fmt: skip
        assert (response.status, (await response.json())["code"]) == (413, "request.too-large")


@pytest.mark.asyncio
async def test_an_upload_without_a_credential_is_401(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path), token=False) as client:
        assert (await client.post(FILES, params={"name": "a.png"}, data=PNG)).status == 401
        nothing_kept(client.app)


@pytest.mark.asyncio
async def test_no_log_record_holds_a_file_name_or_a_query_string(
    tmp_path: Path, logs: Logs
) -> None:
    """The danger: what a person named a file, or any query string, kept in the logs."""
    async with client_for(threads_app(tmp_path)) as client:
        file = await uploaded(client, NAME, PNG)
        await upload(client, NAME, PDF)
        await client.get(f"/api/files/{file['id']}/content?name={NAME}")
    assert logs.events("files.recorded")
    assert logs.events("files.upload_refused")
    for line in logs.lines():
        text = json.dumps(line)
        assert "Quokka" not in text, text
        assert "name=" not in text, text
