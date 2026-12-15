"""GET /api/rooms/{room}/history: a room's events newest first, a page at a time."""

from pathlib import Path

import pytest

from tests.server.kit import client_for, make_app
from tests.server.room_kit import made, post


@pytest.mark.asyncio
async def test_history_pages_newest_first(tmp_path: Path) -> None:
    """A long history reads a page at a time: the cursor is the `before` of the next page."""
    async with client_for(make_app(tmp_path)) as client:
        await made(client, title="One")
        await client.patch("/api/rooms/R-1", json={"title": "Two"})
        await post(client, "/api/rooms/R-1/pause", {"reason": "Lunch"})
        first = await (await client.get("/api/rooms/R-1/history?limit=2")).json()
        rest = await (await client.get(f"/api/rooms/1/history?before={first['cursor']}")).json()
    assert [entry["type"] for entry in first["entries"]] == ["room.paused", "room.renamed"]
    assert first["entries"][0]["reason"] == "Lunch"
    assert (first["entries"][1]["title"], first["entries"][1]["previous"]) == ("Two", "One")
    assert first["cursor"] == first["entries"][1]["seq"]
    assert [entry["type"] for entry in rest["entries"]] == ["room.created"]
    assert rest["cursor"] is None
    assert rest["entries"][0]["at"].endswith("Z")


@pytest.mark.asyncio
@pytest.mark.parametrize("query", ["limit=0", "limit=201", "limit=x", "before=0", "before=x"])
async def test_a_bad_page_query_is_400(tmp_path: Path, query: str) -> None:
    async with client_for(make_app(tmp_path)) as client:
        await made(client)
        response = await client.get(f"/api/rooms/R-1/history?{query}")
        assert response.status == 400
        assert (await response.json())["code"] == "request.bad"
