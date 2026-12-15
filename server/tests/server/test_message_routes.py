"""The message routes: posting with 201 and Location, retries and reused keys, each refusal,
paging a thread newest first, and reading one message by id or number."""

from pathlib import Path

import pytest

from horkos.ledger import NewEvent
from tests.server.kit import client_for
from tests.server.thread_kit import THREADS, call, ledger_of, opened, posted, threads_app

MAIN = THREADS + "/main/messages"


@pytest.mark.asyncio
async def test_a_post_answers_201_with_location(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        status, answer, headers = await call(client, "POST", MAIN, {"text": "  Hello\r\nthere \n"})
        message = answer["message"]
        assert status == 201
        assert headers["Location"] == f"/api/messages/M-{message['seq']}"
        assert message == {"id": f"M-{message['seq']}", "seq": message["seq"], "room": "R-1",
                           "thread": "main", "by": "dana", "via": "token",
                           "at": message["at"], "text": "  Hello\nthere", "files": []}  # fmt: skip
        assert message["at"].endswith("Z")


@pytest.mark.asyncio
async def test_a_retried_key_answers_200_and_a_reused_one_409(tmp_path: Path) -> None:
    """The danger: a client that retries after a timeout posting the same message twice."""
    async with client_for(threads_app(tmp_path)) as client:
        key = {"Idempotency-Key": "post-abc"}
        first = await call(client, "POST", MAIN, {"text": "Once"}, **key)
        again = await call(client, "POST", MAIN, {"text": "Once"}, **key)
        assert (first[0], again[0], again[1]["message"]) == (201, 200, first[1]["message"])
        status, problem, _ = await call(client, "POST", MAIN, {"text": "Twice"}, **key)
        assert (status, problem["code"], problem["message"]) == (
            409, "messages.key-reused", first[1]["message"]["id"])  # fmt: skip


@pytest.mark.asyncio
async def test_each_refusal(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        await opened(client, "API")
        await call(client, "POST", THREADS + "/api/complete", {})
        refusals = [
            (MAIN, {"text": "\n\n"}, 422, "messages.bad-text"),
            (MAIN, {"text": "a\x1b[2Jb"}, 422, "messages.bad-text"),
            (THREADS + "/api/messages", {"text": "late"}, 409, "messages.thread-completed"),
            (THREADS + "/nope/messages", {"text": "x"}, 404, "threads.not-found"),
            ("/api/rooms/R-9/threads/main/messages", {"text": "x"}, 404, "rooms.not-found"),
            (MAIN, {"text": 5}, 400, "request.bad"),
            (MAIN, {"words": "x"}, 400, "request.bad"),
        ]
        for path, body, status, code in refusals:
            found, problem, _ = await call(client, "POST", path, body)
            assert (found, problem["code"]) == (status, code), (path, body)
        _, problem, _ = await call(client, "POST", MAIN, {"text": "a\x1b[2Jb"})
        assert problem["detail"].startswith(
            "The message holds U+001B, a control character, on line 1"
        )
        await call(client, "POST", "/api/rooms/R-1/end", {"reason": "Done"})
        found, problem, _ = await call(client, "POST", MAIN, {"text": "after"})
        assert (found, problem["code"]) == (409, "messages.room-ended")


@pytest.mark.asyncio
async def test_pages_newest_first_with_before(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        seqs = [(await posted(client, "main", f"m{n}"))["seq"] for n in range(5)]
        _, page, _ = await call(client, "GET", MAIN + "?limit=2")
        assert [m["seq"] for m in page["messages"]] == [seqs[4], seqs[3]]
        _, older, _ = await call(client, "GET", f"{MAIN}?limit=2&before={page['cursor']}")
        _, oldest, _ = await call(client, "GET", f"{MAIN}?limit=2&before={older['cursor']}")
        assert [m["seq"] for m in older["messages"] + oldest["messages"]] == [
            seqs[2], seqs[1], seqs[0]]  # fmt: skip
        assert oldest["cursor"] is None
        _, every, _ = await call(client, "GET", MAIN)
        assert len(every["messages"]) == 5
        for query in ("?limit=201", "?limit=x", "?before=0", "?before=M-3"):
            status, problem, _ = await call(client, "GET", MAIN + query)
            assert (status, problem["code"]) == (400, "request.bad"), query


@pytest.mark.asyncio
async def test_one_message_by_id_in_any_case_or_number(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        message = await posted(client, "main", "Found by id")
        seq = message["seq"]
        for reference in (f"M-{seq}", f"m-{seq}", str(seq)):
            status, answer, _ = await call(client, "GET", f"/api/messages/{reference}")
            assert (status, answer["message"]) == (200, message), reference
        ledger_of(client.app).append(NewEvent("note:x", "note.added", "eve", {"text": "x"}))
        for reference in ("1", f"R-{seq}", "M-999", "M-x", "nope"):
            status, problem, _ = await call(client, "GET", f"/api/messages/{reference}")
            assert (status, problem["code"]) == (404, "messages.not-found"), reference
        _, problem, _ = await call(client, "GET", "/api/messages/M-999")
        assert problem["detail"] == "There's no message M-999."


@pytest.mark.asyncio
async def test_the_prefix_is_display_only(tmp_path: Path) -> None:
    """Changing messages.id_prefix renames every id, old ones included: the seq is the id."""
    async with client_for(threads_app(tmp_path, {"messages": {"id_prefix": "MSG"}})) as client:
        message = await posted(client, "main", "Hi")
        assert message["id"] == f"MSG-{message['seq']}"
        assert (await call(client, "GET", f"/api/messages/msg-{message['seq']}"))[0] == 200
        assert (await call(client, "GET", f"/api/messages/M-{message['seq']}"))[0] == 404
