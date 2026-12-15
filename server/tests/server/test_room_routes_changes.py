"""PATCH /api/rooms/{room} and POST .../pause, resume and end: changed, unchanged and refused,
If-Match, and who is recorded: by the operator's handle, via the token or a browser session."""

import re
from pathlib import Path

import pytest

from tests.server.kit import client_for, make_app
from tests.server.room_kit import made, post, rooms_app


@pytest.mark.asyncio
async def test_each_change_answers_with_the_room_and_its_etag(tmp_path: Path) -> None:
    """Every change says whether it changed anything, with the room as it is now."""
    async with client_for(make_app(tmp_path)) as client:
        await made(client, title="One", paused=True)
        renamed = await client.patch("/api/rooms/R-1", json={"title": "Two"})
        body = await renamed.json()
        assert (renamed.status, body["changed"], body["room"]["title"]) == (200, True, "Two")
        assert renamed.headers["ETag"] == f'"{body["room"]["revision"]}"'
        same = await (await client.patch("/api/rooms/r-1", json={"title": " Two "})).json()
        assert same["changed"] is False
        resumed = await post(client, "/api/rooms/1/resume", {"reason": "Back"})
        again = await post(client, "/api/rooms/1/resume")
        paused = await post(client, "/api/rooms/R-1/pause")
        ended = await post(client, "/api/rooms/R-1/end", {"reason": "Shipped"})
        twice = await post(client, "/api/rooms/R-1/end")
    assert (resumed[1]["changed"], resumed[1]["room"]["status"]) == (True, "active")
    assert resumed[1]["room"]["changed"]["reason"] == "Back"
    assert (again[0], again[1]["changed"]) == (200, False)
    assert (paused[1]["changed"], paused[1]["room"]["status"]) == (True, "paused")
    assert (ended[1]["room"]["status"], ended[1]["room"]["changed"]["reason"]) == (
        "ended",
        "Shipped",
    )
    assert (twice[0], twice[1]["changed"]) == (200, False)


@pytest.mark.asyncio
async def test_refusals_carry_their_code_and_fix(tmp_path: Path) -> None:
    """Each refusal says what happened and what to do, as a problem detail with its code."""
    async with client_for(make_app(tmp_path)) as client:
        await made(client)
        await made(client, paused=True)
        too_many = await post(client, "/api/rooms/R-2/resume")
        no_reason = await post(client, "/api/rooms/R-1/end")
        bad_reason = await post(client, "/api/rooms/R-1/pause", {"reason": "a\u202eb"})
        bad_title = await client.patch("/api/rooms/R-1", json={"title": "   "})
        bad_title_body = await bad_title.json()
        await post(client, "/api/rooms/R-1/end", {"reason": "Done"})
        ended = await post(client, "/api/rooms/R-1/pause")
        missing = await post(client, "/api/rooms/R-7/pause")
    assert (too_many[0], too_many[1]["code"], too_many[1]["active"]) == (
        409, "rooms.too-many-active", ["R-1"])  # fmt: skip
    assert (no_reason[0], no_reason[1]["code"]) == (422, "rooms.reason-required")
    assert "--reason" in no_reason[1]["fix"]
    assert (bad_reason[0], bad_reason[1]["code"]) == (422, "rooms.bad-reason")
    assert "U+202E" in bad_reason[1]["detail"]
    assert (bad_title.status, bad_title_body["code"]) == (422, "rooms.bad-title")
    assert (ended[0], ended[1]["code"]) == (409, "rooms.ended")
    assert ended[1]["detail"] == "R-1 has ended, so it can't be paused."
    assert (missing[0], missing[1]["code"]) == (404, "rooms.not-found")
    for answer in (too_many[1], no_reason[1], ended[1], missing[1]):
        assert {"type", "title", "status", "detail", "code", "fix", "request_id"} <= set(answer)


@pytest.mark.asyncio
async def test_if_match_refuses_a_stale_change(tmp_path: Path) -> None:
    """A change decided on an old view is refused with 412 and the room's current revision."""
    async with client_for(make_app(tmp_path)) as client:
        room = await made(client, title="One")
        old = f'"{room["revision"]}"'
        await client.patch("/api/rooms/R-1", json={"title": "Two"}, headers={"If-Match": old})
        stale = await client.patch("/api/rooms/R-1", json={"title": "Three"},
                                   headers={"If-Match": old})  # fmt: skip
        answer = await stale.json()
        current = (await (await client.get("/api/rooms/R-1")).json())["room"]
    assert (stale.status, answer["code"]) == (412, "rooms.changed")
    assert answer["revision"] == current["revision"] != room["revision"]
    assert answer["fix"] == "reload the room and decide again."
    assert current["title"] == "Two"


@pytest.mark.asyncio
async def test_if_match_forms(tmp_path: Path) -> None:
    """* matches any room; a weak tag never does, since If-Match compares strongly; a list
    matches when one of its tags does; anything else isn't an entity tag."""
    async with client_for(make_app(tmp_path)) as client:
        room = await made(client, paused=True)
        tag = f'"{room["revision"]}"'

        async def pause(value: str) -> int:
            return (await post(client, "/api/rooms/R-1/pause", {}, **{"If-Match": value}))[0]

        assert await pause("*") == 200
        assert await pause(f"W/{tag}") == 412
        assert await pause(f'"abc", {tag}') == 200
        assert await pause('"0"') == 412
        assert await pause("418") == 400


@pytest.mark.asyncio
async def test_a_bad_body_is_refused_before_a_missing_room(tmp_path: Path) -> None:
    """By the order of checks, a request with two problems always gets the same answer."""
    async with client_for(make_app(tmp_path)) as client:
        unreadable = await client.patch("/api/rooms/R-9", json={"name": "x"})
        bad_text = await client.patch("/api/rooms/R-9", json={"title": ""})
        assert unreadable.status == 400
        assert (bad_text.status, (await bad_text.json())["code"]) == (422, "rooms.bad-title")


@pytest.mark.asyncio
async def test_via_is_the_token_or_the_browser_session(tmp_path: Path) -> None:
    """The record says how the operator signed in, as the access step labels it, never the
    credential itself; by is the operator's handle."""
    app = make_app(tmp_path)
    async with client_for(app) as operator, client_for(app, token=False) as browser:
        await made(operator, paused=True)
        code = (await (await operator.post("/api/auth/sign-in-codes")).json())["code"]
        session = (await (await browser.post("/api/auth/session", json={"code": code})).json())[
            "session"
        ]
        mine = {"Authorization": f"Bearer {session}"}
        answer = await (await browser.post("/api/rooms/R-1/end", json={"reason": "x"},
                                           headers=mine)).json()  # fmt: skip
        history = await (await operator.get("/api/rooms/R-1/history")).json()
    created, changed = answer["room"]["created"], answer["room"]["changed"]
    assert (created["by"], created["via"]) == ("dana", "token")
    assert changed["by"] == "dana"
    assert re.fullmatch(r"session:[0-9a-f]{8}", changed["via"])
    assert session not in str(history)
    assert history["entries"][0]["via"] == changed["via"]


@pytest.mark.asyncio
async def test_settings_come_from_the_rooms_section(tmp_path: Path) -> None:
    """max_active and reason_required are the config's, not the code's."""
    async with client_for(rooms_app(tmp_path, max_active=2, reason_required=["pause"])) as c:
        await made(c)
        await made(c)
        assert (await post(c, "/api/rooms/R-1/pause"))[1]["code"] == "rooms.reason-required"
        assert (await post(c, "/api/rooms/R-1/end"))[0] == 200
