"""The rooms API's bodies: a JSON object with known keys only, each of its type, read as UTF-8,
or 400 request.bad naming what's wrong, never echoing the value."""

from pathlib import Path

import pytest

from tests.server.kit import client_for, make_app
from tests.server.room_kit import made


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("path", "body", "detail"),
    [
        ("/api/rooms", b"[]", "The body must be a JSON object."),
        ("/api/rooms", b"not json", "The body isn't JSON in UTF-8."),
        ("/api/rooms", b'{"title": "\xff"}', "The body isn't JSON in UTF-8."),
        ("/api/rooms", b'{"titel": "x"}', "The body has a key this route doesn't take: titel."),
        ("/api/rooms", b'{"title": 3}', "The body's title must be text or null."),
        ("/api/rooms", b'{"paused": "yes"}', "The body's paused must be true or false."),
        ("/api/rooms", b'{"paused": null}', "The body's paused must be true or false."),
        ("/api/rooms/R-1/pause", b'{"reason": 5}', "The body's reason must be text or null."),
        ("/api/rooms/R-1/end", b'{"reason": "x", "why": 1}',
         "The body has a key this route doesn't take: why."),
    ],
)  # fmt: skip
async def test_a_body_the_api_cant_read_is_400(
    tmp_path: Path, path: str, body: bytes, detail: str
) -> None:
    """A typo in a key is never a setting quietly ignored, and a wrong type never guessed."""
    async with client_for(make_app(tmp_path)) as client:
        await made(client)
        response = await client.post(path, data=body, headers={"Content-Type": "application/json"})
        answer = await response.json()
    assert (response.status, answer["code"], answer["detail"]) == (400, "request.bad", detail)


@pytest.mark.asyncio
@pytest.mark.parametrize(("body", "detail"), [
    (b"{}", "The body needs title."),
    (b'{"title": null}', "The body's title must be text."),
    (b'{"title": "x", "paused": true}', "The body has a key this route doesn't take: paused."),
])  # fmt: skip
async def test_a_rename_needs_a_title(tmp_path: Path, body: bytes, detail: str) -> None:
    async with client_for(make_app(tmp_path)) as client:
        await made(client)
        response = await client.patch("/api/rooms/R-1", data=body)
        answer = await response.json()
    assert (response.status, answer["detail"]) == (400, detail)


@pytest.mark.asyncio
async def test_an_unknown_charset_is_still_read_as_utf8(tmp_path: Path) -> None:
    """A body that names a charset Python doesn't know isn't a 500: it's read as UTF-8."""
    async with client_for(make_app(tmp_path)) as client:
        unknown = {"Content-Type": "application/json; charset=nope"}
        body = '{"title": "Écoles"}'.encode()
        response = await client.post("/api/rooms", data=body, headers=unknown)
        answer = await response.json()
    assert (response.status, answer["room"]["title"]) == (201, "Écoles")


@pytest.mark.asyncio
async def test_null_and_empty_bodies_mean_nothing_given(tmp_path: Path) -> None:
    """A change with no body, or a null reason, is a change with no reason."""
    async with client_for(make_app(tmp_path)) as client:
        await made(client)
        paused = await client.post("/api/rooms/R-1/pause", data=b"  ")
        resumed = await client.post("/api/rooms/R-1/resume", json={"reason": None})
        assert (paused.status, resumed.status) == (200, 200)
        assert (await resumed.json())["room"]["changed"]["reason"] is None


@pytest.mark.asyncio
async def test_many_unknown_keys_are_named_three_at_most(tmp_path: Path) -> None:
    """The detail stays short, whatever a client sends."""
    async with client_for(make_app(tmp_path)) as client:
        response = await client.post("/api/rooms", json={"d": 1, "a": 1, "c": 1, "b": 1})
        answer = await response.json()
    assert answer["detail"] == "The body has a key this route doesn't take: a, b, c."
