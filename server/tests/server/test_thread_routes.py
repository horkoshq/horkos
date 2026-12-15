"""GET and POST /api/rooms/{room}/threads, one thread, and its history: credentials, statuses,
Location and ETag, retries by Idempotency-Key, the list's order and filters, and paging."""

from pathlib import Path

import pytest

from tests.server.kit import client_for, make_app
from tests.server.thread_kit import THREADS, call, opened, posted, threads_app

THREAD = THREADS + "/checkout-api"
ROUTES = [
    ("GET", THREADS), ("POST", THREADS), ("GET", THREAD), ("GET", THREAD + "/history"),
    ("PATCH", THREAD), ("POST", THREAD + "/tags"), ("POST", THREAD + "/complete"),
    ("POST", THREAD + "/reopen"), ("GET", THREAD + "/messages"), ("POST", THREAD + "/messages"),
    ("GET", "/api/messages/M-1"),
]  # fmt: skip


@pytest.mark.asyncio
@pytest.mark.parametrize(("method", "path"), ROUTES)
async def test_every_route_needs_a_credential(tmp_path: Path, method: str, path: str) -> None:
    """No route about threads or messages is open: another user's program can't read a word."""
    async with client_for(make_app(tmp_path), token=False) as client:
        response = await client.request(method, path, json={"title": "x", "text": "x"})
        assert response.status == 401
        assert (await response.json())["code"].startswith("auth.")


@pytest.mark.asyncio
async def test_open_answers_201_with_location_and_etag(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        status, answer, headers = await call(
            client, "POST", THREADS, {"title": "Checkout API", "tags": ["backend"]}
        )
        thread = answer["thread"]
        assert status == 201
        assert headers["Location"] == "/api/rooms/R-1/threads/checkout-api"
        assert headers["ETag"] == f'"{thread["revision"]}"'
        assert (thread["ref"], thread["title"], thread["status"], thread["tags"], thread["main"],
                thread["last_message"]) == ("R-1/checkout-api", "Checkout API", "open",
                                            ["backend"], False, None)  # fmt: skip
        status, got, headers = await call(client, "GET", "/api/rooms/r-1/threads/CHECKOUT-API")
        assert (status, got["thread"], headers["ETag"]) == (200, thread, f'"{thread["revision"]}"')


@pytest.mark.asyncio
async def test_a_retried_key_answers_200_and_a_reused_one_409(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        key = {"Idempotency-Key": "open-abc"}
        first = await call(client, "POST", THREADS, {"title": "Docs"}, **key)
        again = await call(client, "POST", THREADS, {"title": "Docs"}, **key)
        assert (first[0], again[0], again[1]["thread"]) == (201, 200, first[1]["thread"])
        status, problem, _ = await call(client, "POST", THREADS, {"title": "Other"}, **key)
        assert (status, problem["code"], problem["thread"]) == (409, "threads.key-reused",
                                                                "R-1/docs")  # fmt: skip
        status, problem, _ = await call(client, "POST", THREADS, {"title": "x"},
                                        **{"Idempotency-Key": "bad key"})  # fmt: skip
        assert (status, problem["code"]) == (400, "request.bad")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({"title": "Docs", "id": "main"}, 422, "threads.bad-id"),
        ({"title": "Docs", "id": "Docs"}, 422, "threads.bad-id"),
        ({"title": ""}, 422, "threads.bad-title"),
        ({"title": "Docs", "tags": ["Bad Tag"]}, 422, "threads.bad-tag"),
        ({"title": "Docs", "tags": ["ops"]}, 422, "threads.unknown-tag"),
        ({"title": "Docs", "tags": ["backend", "release", "infra"]}, 422, "threads.too-many-tags"),
        ({"title": "Docs", "colour": "red"}, 400, "request.bad"),
        ({"title": 7}, 400, "request.bad"),
        ({"title": "Docs", "tags": "backend"}, 400, "request.bad"),
        ({"title": "Docs", "tags": [1]}, 400, "request.bad"),
        ({}, 400, "request.bad"),
    ],
)
async def test_an_opening_refused(tmp_path: Path, body: dict[str, object], status: int,
                                  code: str) -> None:  # fmt: skip
    sections = {"threads": {"tags": ["backend", "release", "infra"], "max_tags": 2}}
    async with client_for(threads_app(tmp_path, sections)) as client:
        found, problem, _ = await call(client, "POST", THREADS, body)
        assert (found, problem["code"]) == (status, code)
        if status == 400:
            assert "Docs" not in problem["detail"]
            assert "red" not in problem["detail"]


@pytest.mark.asyncio
async def test_taken_ids_too_many_open_and_ended_rooms(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path, {"threads": {"max_open": 2}})) as client:
        await opened(client, "Checkout API")
        status, problem, _ = await call(
            client, "POST", THREADS, {"title": "x", "id": "checkout-api"}
        )
        assert (status, problem["code"]) == (409, "threads.id-taken")
        status, problem, _ = await call(client, "POST", THREADS, {"title": "More"})
        assert (status, problem["code"], problem["open"], problem["max_open"]) == (
            409,
            "threads.too-many-open",
            ["main", "checkout-api"],
            2,
        )
        assert problem["fix"].startswith("complete an open thread first")
        await call(client, "POST", "/api/rooms/R-1/end", {"reason": "Done"})
        status, problem, _ = await call(client, "POST", THREADS, {"title": "Late"})
        assert (status, problem["code"]) == (409, "threads.room-ended")


@pytest.mark.asyncio
async def test_unknown_rooms_and_threads(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        assert (await call(client, "GET", "/api/rooms/R-9/threads"))[1]["code"] == "rooms.not-found"
        status, problem, _ = await call(client, "GET", THREADS + "/nope")
        assert (status, problem["code"], problem["room"]) == (404, "threads.not-found", "R-1")
        assert problem["fix"] == "use a thread's id: horkos threads --room R-1 --all lists them."
        assert (await call(client, "GET", "/api/rooms/R-9/threads/main"))[0] == 404


@pytest.mark.asyncio
async def test_the_list_order_counts_and_filters(tmp_path: Path) -> None:
    """main first, then open by latest activity, then completed; tag keeps threads with every
    tag given; status picks statuses; counts are of every thread, main included."""
    async with client_for(threads_app(tmp_path)) as client:
        await opened(client, "Quiet", tags=["backend"])
        await opened(client, "Busy", tags=["backend", "release"])
        await opened(client, "Done")
        await call(client, "POST", THREADS + "/done/complete", {})
        await posted(client, "quiet", "Now the busiest")
        _, listing, _ = await call(client, "GET", THREADS)
        assert [t["id"] for t in listing["threads"]] == ["main", "quiet", "busy", "done"]
        assert (listing["counts"], listing["max_open"]) == ({"open": 3, "completed": 1}, 50)
        assert listing["threads"][1]["last_message"]["by"] == "dana"
        _, tagged, _ = await call(client, "GET", THREADS + "?tag=backend&tag=release")
        assert [t["id"] for t in tagged["threads"]] == ["busy"]
        _, done, _ = await call(client, "GET", THREADS + "?status=completed")
        assert [t["id"] for t in done["threads"]] == ["done"]
        status, problem, _ = await call(client, "GET", THREADS + "?status=archived")
        assert (status, problem["code"]) == (400, "request.bad")


@pytest.mark.asyncio
async def test_history_pages_newest_first(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        await opened(client, "API")
        await call(client, "PATCH", THREADS + "/api", {"title": "API v2"})
        await call(client, "POST", THREADS + "/api/complete", {"reason": "Shipped"})
        _, page, _ = await call(client, "GET", THREADS + "/api/history?limit=2")
        assert [e["type"] for e in page["entries"]] == ["thread.completed", "thread.renamed"]
        _, older, _ = await call(
            client, "GET", f"{THREADS}/api/history?limit=2&before={page['cursor']}"
        )
        assert ([e["type"] for e in older["entries"]], older["cursor"]) == (["thread.opened"], None)
        _, main, _ = await call(client, "GET", THREADS + "/main/history")
        assert main == {"entries": [], "cursor": None}
        status, problem, _ = await call(client, "GET", THREADS + "/api/history?limit=0")
        assert (status, problem["code"]) == (400, "request.bad")
