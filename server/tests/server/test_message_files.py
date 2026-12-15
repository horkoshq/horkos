"""Attachments over the API: a post attaching files uploaded to its room, a message posted before
attachments, a files field of the wrong shape, and another room's file refused."""

from pathlib import Path

import pytest

from horkos.ledger import NewEvent
from horkos.rooms import Create
from horkos.server.context import CONTEXT
from tests.server.file_kit import PDF, PNG, uploaded
from tests.server.kit import client_for
from tests.server.thread_kit import THREADS, call, ledger_of, threads_app

MAIN = THREADS + "/main/messages"


@pytest.mark.asyncio
async def test_a_message_shows_its_files_in_the_order_attached(tmp_path: Path) -> None:
    """A client renders an attachment from the message alone, in the order the poster chose,
    and it must read the same in the answer, the page and the message by id."""
    async with client_for(threads_app(tmp_path)) as client:
        png = await uploaded(client, "checkout bug.png", PNG)
        pdf = await uploaded(client, "report.pdf", PDF)
        body = {"text": "The retry path fails here.", "files": [pdf["id"], str(png["seq"])]}
        status, answer, headers = await call(client, "POST", MAIN, body)
        assert status == 201, answer
        assert answer["message"]["files"] == [pdf, png]
        _, page, _ = await call(client, "GET", MAIN)
        assert page["messages"][0]["files"] == [pdf, png]
        _, one, _ = await call(client, "GET", headers["Location"])
        assert one["message"] == answer["message"]


@pytest.mark.asyncio
async def test_a_message_posted_before_attachments_reads_with_none(tmp_path: Path) -> None:
    """Every ledger already holds version 1 messages: they must read in the new shape."""
    app = threads_app(tmp_path)
    old = {"room": "R-1", "thread": "main", "text": "Hello", "via": "token"}
    seq = ledger_of(app).append(NewEvent("messages:R-1/main", "message.posted", "dana", old)).seq
    async with client_for(app) as client:
        _, page, _ = await call(client, "GET", MAIN)
        assert page["messages"][0]["files"] == []
        _, one, _ = await call(client, "GET", f"/api/messages/M-{seq}")
        assert (one["message"]["text"], one["message"]["files"]) == ("Hello", [])


@pytest.mark.asyncio
@pytest.mark.parametrize("files", ["F-1", [1], None, [["F-1"]]])
async def test_files_that_arent_a_list_of_text(tmp_path: Path, files: object) -> None:
    """A body no rule could make sense of is refused as every other body field is, naming the
    field and never its value."""
    async with client_for(threads_app(tmp_path)) as client:
        status, problem, _ = await call(client, "POST", MAIN, {"text": "Hi", "files": files})
        assert (status, problem["code"]) == (400, "request.bad")
        assert problem["detail"] == "The body's files must be a list of text."


@pytest.mark.asyncio
async def test_another_rooms_file_is_refused_as_a_problem_detail(tmp_path: Path) -> None:
    """A message pointing into another room would let one room read another's files."""
    app = threads_app(tmp_path, {"rooms": {"max_active": 2}})
    app[CONTEXT].rooms.handle(Create(by="dana", via="token"))
    async with client_for(app) as client:
        response = await client.post("/api/rooms/R-2/files", params={"name": "a.png"}, data=PNG)
        elsewhere = (await response.json())["file"]["id"]
        status, problem, _ = await call(client, "POST", MAIN, {"text": "Hi", "files": [elsewhere]})
    assert (status, problem["code"], problem["status"]) == (422, "messages.file-elsewhere", 422)
    assert problem["detail"] == f"{elsewhere} belongs to R-2, not R-1."
    assert problem["fix"] == ("upload it to R-1, then attach the new id: a message attaches only "
                              "its own room's files.")  # fmt: skip
    assert (problem["file"], problem["room"]) == (elsewhere, "R-2")
