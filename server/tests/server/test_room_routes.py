"""GET and POST /api/rooms, GET /api/rooms/{room} and its history: credentials, statuses,
Location and ETag, retries by Idempotency-Key, the list's order and filter, and paging."""

from pathlib import Path

import pytest

from tests.server.kit import client_for, make_app
from tests.server.room_kit import made, post, rooms_app

ROUTES = [
    ("GET", "/api/rooms"),
    ("POST", "/api/rooms"),
    ("GET", "/api/rooms/R-1"),
    ("GET", "/api/rooms/R-1/history"),
    ("PATCH", "/api/rooms/R-1"),
    ("POST", "/api/rooms/R-1/pause"),
    ("POST", "/api/rooms/R-1/resume"),
    ("POST", "/api/rooms/R-1/end"),
]


@pytest.mark.asyncio
@pytest.mark.parametrize(("method", "path"), ROUTES)
async def test_every_route_needs_a_credential(tmp_path: Path, method: str, path: str) -> None:
    """No route about rooms is open: another user's program can't read or change one."""
    async with client_for(make_app(tmp_path), token=False) as client:
        response = await client.request(method, path, json={"title": "x"})
        assert response.status == 401
        assert (await response.json())["code"].startswith("auth.")


@pytest.mark.asyncio
async def test_create_answers_201_with_location_and_etag(tmp_path: Path) -> None:
    """A client finds the new room at Location, and can send its ETag back as If-Match."""
    async with client_for(make_app(tmp_path)) as client:
        response = await client.post("/api/rooms", json={"title": "Checkout redesign"})
        room = (await response.json())["room"]
        assert response.status == 201
        assert response.headers["Location"] == "/api/rooms/R-1"
        assert response.headers["ETag"] == f'"{room["revision"]}"'
        assert (room["id"], room["number"], room["title"], room["status"]) == (
            "R-1", 1, "Checkout redesign", "active")  # fmt: skip
        assert room["created"] == room["changed"]
        assert (room["created"]["by"], room["created"]["via"]) == ("dana", "token")
        got = await client.get("/api/rooms/r-1")
        assert got.headers["ETag"] == f'"{room["revision"]}"'
        assert (await got.json())["room"] == room


@pytest.mark.asyncio
async def test_an_empty_body_opens_a_room_titled_by_default(tmp_path: Path) -> None:
    async with client_for(make_app(tmp_path)) as client:
        response = await client.post("/api/rooms")
        assert response.status == 201
        assert (await response.json())["room"]["title"] == "Room 1"


@pytest.mark.asyncio
async def test_a_retried_key_answers_200_and_a_reused_one_409(tmp_path: Path) -> None:
    """A retry after a timeout never opens two rooms; a key reused for a new room is refused."""
    async with client_for(make_app(tmp_path)) as client:
        key = {"Idempotency-Key": "abc-123"}
        first = await post(client, "/api/rooms", {"title": "One", "paused": True}, **key)
        again = await post(client, "/api/rooms", {"title": "One", "paused": True}, **key)
        other = await post(client, "/api/rooms", {"title": "Two", "paused": True}, **key)
        listed = await (await client.get("/api/rooms")).json()
    assert (first[0], again[0]) == (201, 200)
    assert first[1]["room"] == again[1]["room"]
    assert other[0] == 409
    assert (other[1]["code"], other[1]["room"]) == ("rooms.key-reused", "R-1")
    assert "abc-123" not in other[1]["detail"]
    assert len(listed["rooms"]) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("key", ["", "k" * 65, "a key", "clé"])
async def test_a_bad_idempotency_key_is_400(tmp_path: Path, key: str) -> None:
    """A key that isn't 1 to 64 visible ASCII characters can't be stored as a ledger key."""
    async with client_for(make_app(tmp_path)) as client:
        status, answer = await post(client, "/api/rooms", {}, **{"Idempotency-Key": key})
    assert (status, answer["code"]) == (400, "request.bad")
    assert answer["detail"] == "Idempotency-Key must be 1 to 64 visible ASCII characters."


@pytest.mark.asyncio
async def test_create_beyond_max_active_is_409_naming_the_active_rooms(tmp_path: Path) -> None:
    async with client_for(make_app(tmp_path)) as client:
        await made(client)
        status, answer = await post(client, "/api/rooms", {"title": "Two"})
        paused = await post(client, "/api/rooms", {"title": "Two", "paused": True})
    assert (status, answer["code"], answer["active"], answer["max_active"]) == (
        409, "rooms.too-many-active", ["R-1"], 1)  # fmt: skip
    assert answer["fix"].startswith("pause or end an active room first")
    assert answer["request_id"]
    assert paused[0] == 201


@pytest.mark.asyncio
async def test_the_list_orders_counts_and_filters(tmp_path: Path) -> None:
    """Active first, then paused, then ended, the latest change first in each."""
    async with client_for(rooms_app(tmp_path, max_active=2)) as client:
        for title in ("A", "B"):
            await made(client, title=title, paused=True)
        await made(client, title="C")
        await post(client, "/api/rooms/R-1/end", {"reason": "Done"})
        everything = await (await client.get("/api/rooms")).json()
        live = await (await client.get("/api/rooms?status=active&status=paused")).json()
        ended = await (await client.get("/api/rooms?status=ended")).json()
        bad = await client.get("/api/rooms?status=open")
        refused = await bad.json()
    assert [room["id"] for room in everything["rooms"]] == ["R-3", "R-2", "R-1"]
    assert everything["counts"] == {"active": 1, "paused": 1, "ended": 1}
    assert everything["max_active"] == 2
    assert [room["id"] for room in live["rooms"]] == ["R-3", "R-2"]
    assert [room["id"] for room in ended["rooms"]] == ["R-1"]
    assert bad.status == 400
    assert refused["detail"] == "status must be active, paused or ended."


@pytest.mark.asyncio
async def test_a_missing_room_is_404_with_its_fix(tmp_path: Path) -> None:
    async with client_for(make_app(tmp_path)) as client:
        for path in ("/api/rooms/R-9", "/api/rooms/9/history", "/api/rooms/nope"):
            response = await client.get(path)
            answer = await response.json()
            assert (response.status, answer["code"]) == (404, "rooms.not-found")
            assert "horkos rooms --all" in answer["fix"]
