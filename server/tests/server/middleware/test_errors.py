"""errors.py: every error becomes a problem detail; redirects pass through."""

from pathlib import Path

import pytest

from tests.log_kit import Logs
from tests.server.kit import client_for, make_app


@pytest.mark.asyncio
async def test_a_redirect_a_route_raises_passes_through(tmp_path: Path) -> None:
    async with client_for(make_app(tmp_path)) as client:
        response = await client.get("/test/moved", allow_redirects=False)
    assert response.status == 302
    assert response.headers["Location"] == "/healthz"
    assert response.headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.asyncio
async def test_a_failure_is_logged_with_its_traceback_and_answered_with_500(
    tmp_path: Path, logs: Logs
) -> None:
    async with client_for(make_app(tmp_path)) as client:
        response = await client.get("/test/boom")
        problem = await response.json()
    assert problem == {
        "type": "about:blank",
        "title": "Internal Server Error",
        "status": 500,
        "detail": "Something went wrong on the server.",
        "code": "internal.unexpected",
        "request_id": response.headers["X-Request-Id"],
        "error_id": problem["error_id"],
    }
    failed = logs.one("request.failed")  # Logged once, here, at the boundary.
    error: dict[str, object] = failed["error"]  # pyright: ignore[reportAssignmentType]
    assert failed["level"] == "error"
    assert failed["context"] == {"request_id": response.headers["X-Request-Id"]}
    assert (error["id"], error["code"]) == (problem["error_id"], "internal.unexpected")
    assert error["affected"] == "the request GET /test/boom"
    assert "RuntimeError" in str(error["traceback"])
