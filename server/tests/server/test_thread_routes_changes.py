"""PATCH, tags, complete and reopen on /api/rooms/{room}/threads/{thread}: each success and its
unchanged form, If-Match and 412, posting never moving the revision, each refusal, and bodies the
API can't read."""

from pathlib import Path
from typing import Any

import pytest

from tests.server.kit import client_for
from tests.server.thread_kit import THREADS, call, opened, posted, threads_app

API = THREADS + "/api"


@pytest.mark.asyncio
async def test_each_change_and_its_unchanged_form(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        await opened(client, "API", tags=["backend"])
        steps: list[tuple[str, str, object, bool]] = [
            ("PATCH", API, {"title": "API v2"}, True),
            ("PATCH", API, {"title": " API  v2 "}, False),
            ("POST", API + "/tags", {"add": ["release"], "remove": ["backend"]}, True),
            ("POST", API + "/tags", {"add": ["release"], "remove": ["backend"]}, False),
            ("POST", API + "/complete", {"reason": "Shipped"}, True),
            ("POST", API + "/complete", None, False),
            ("POST", API + "/reopen", {}, True),
            ("POST", API + "/reopen", {"reason": None}, False),
        ]
        answer: dict[str, Any] = {}
        for method, path, body, changed in steps:
            status, answer, headers = await call(client, method, path, body)
            assert (status, answer["changed"]) == (200, changed), (path, body)
            assert headers["ETag"] == f'"{answer["thread"]["revision"]}"'
        thread: dict[str, Any] = answer["thread"]
        assert (thread["title"], thread["tags"], thread["status"]) == (
            "API v2",
            ["release"],
            "open",
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("path", "body"),
    [(API, {"title": "New"}), (API + "/tags", {"add": ["x"]}), (API + "/complete", {}),
     (API + "/reopen", {})],
)  # fmt: skip
async def test_a_stale_if_match_is_412_and_posting_never_moves_the_revision(
    tmp_path: Path, path: str, body: dict[str, object]
) -> None:
    """The danger: a rename refused because someone posted, or one applied to a stale view."""
    async with client_for(threads_app(tmp_path)) as client:
        thread = await opened(client, "API")
        await posted(client, "api", "A post in between")
        _, after, _ = await call(client, "GET", API)
        assert after["thread"]["revision"] == thread["revision"]
        if path.endswith("/reopen"):
            thread = (await call(client, "POST", API + "/complete", {}))[1]["thread"]
        current = f'"{thread["revision"]}"'
        stale = f'"{thread["revision"] - 1}"'
        status, problem, _ = await call(client, "POST" if path != API else "PATCH", path, body,
                                        **{"If-Match": stale})  # fmt: skip
        assert (status, problem["code"], problem["revision"]) == (
            412, "threads.changed", thread["revision"])  # fmt: skip
        status, answer, _ = await call(client, "POST" if path != API else "PATCH", path, body,
                                       **{"If-Match": f"W/{current}, {current}"})  # fmt: skip
        assert (status, answer["changed"]) == (200, True)


@pytest.mark.asyncio
async def test_each_refusal(tmp_path: Path) -> None:
    sections = {"threads": {"tags": ["backend"], "max_tags": 1, "reason_required": ["complete"],
                            "max_open": 2}}  # fmt: skip
    async with client_for(threads_app(tmp_path, sections)) as client:
        await opened(client, "API", tags=["backend"])
        refusals: list[tuple[str, str, object, int, str]] = [
            ("PATCH", THREADS + "/main", {"title": "x"}, 409, "threads.main-fixed"),
            ("POST", THREADS + "/main/complete", {"reason": "x"}, 409, "threads.main-fixed"),
            ("POST", API + "/tags", {"add": ["ops"]}, 422, "threads.unknown-tag"),
            ("POST", API + "/tags", {"add": ["Bad"]}, 422, "threads.bad-tag"),
            ("POST", API + "/complete", {}, 422, "threads.reason-required"),
            ("POST", API + "/complete", {"reason": "\x1b[2J"}, 422, "threads.bad-reason"),
            ("PATCH", API, {"title": "a\u202eb"}, 422, "threads.bad-title"),
            ("PATCH", THREADS + "/nope", {"title": "x"}, 404, "threads.not-found"),
        ]
        for method, path, body, status, code in refusals:
            found, problem, _ = await call(client, method, path, body)
            assert (found, problem["code"]) == (status, code), (path, body)
            assert problem["fix"]
        await call(client, "POST", API + "/complete", {"reason": "Done"})
        await opened(client, "Other")
        found, problem, _ = await call(client, "POST", API + "/reopen", {})
        assert (found, problem["code"]) == (409, "threads.too-many-open")
        await call(client, "POST", "/api/rooms/R-1/end", {"reason": "Done"})
        found, problem, _ = await call(client, "PATCH", API, {"title": "x"})
        assert (found, problem["code"]) == (409, "threads.room-ended")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("path", "body", "detail"),
    [
        (
            API,
            {"title": "x", "colour": "red"},
            "The body has a key this route doesn't take: colour.",
        ),
        (API, {}, "The body needs title."),
        (API + "/tags", {}, "The body needs add or remove, with at least one tag."),
        (
            API + "/tags",
            {"add": [], "remove": []},
            "The body needs add or remove, with at least one tag.",
        ),
        (API + "/tags", {"add": ["a"], "remove": ["a"]}, "A tag can't be in both add and remove."),
        (API + "/tags", {"add": "a"}, "The body's add must be a list of text."),
        (API + "/complete", {"reason": 3}, "The body's reason must be text or null."),
        (API + "/complete", ["x"], "The body must be a JSON object."),
    ],
)
async def test_bodies_the_api_cant_read(tmp_path: Path, path: str, body: object,
                                        detail: str) -> None:  # fmt: skip
    async with client_for(threads_app(tmp_path)) as client:
        await opened(client, "API")
        status, problem, _ = await call(client, "PATCH" if path == API else "POST", path, body)
        assert (status, problem["code"], problem["detail"]) == (400, "request.bad", detail)


@pytest.mark.asyncio
async def test_a_body_that_isnt_json(tmp_path: Path) -> None:
    async with client_for(threads_app(tmp_path)) as client:
        await opened(client, "API")
        response = await client.patch(API, data=b"\xff{", headers={"If-Match": '"1"'})
        assert (response.status, (await response.json())["detail"]) == (
            400, "The body isn't JSON in UTF-8.")  # fmt: skip
        response = await client.patch(API, json={"title": "x"}, headers={"If-Match": "nope"})
        assert response.status == 400
