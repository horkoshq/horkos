"""routes.py: /healthz, and the only routes the server ships."""

from pathlib import Path

import pytest

from horkos.server import create_app
from tests.server.kit import client_for, make_app, server_context


@pytest.mark.asyncio
async def test_healthz_is_ok_while_the_ledger_is_open(tmp_path: Path) -> None:
    async with client_for(make_app(tmp_path)) as client:
        response = await client.get("/healthz")
        assert response.status == 200
        assert await response.json() == {"status": "ok"}
        assert response.content_type == "application/json"


@pytest.mark.asyncio
async def test_healthz_is_503_with_a_problem_once_the_ledger_is_closed(tmp_path: Path) -> None:
    context = server_context(tmp_path)
    async with client_for(create_app(context)) as client:
        context.ledger.close()
        response = await client.get("/healthz")
        assert response.status == 503
        assert response.content_type == "application/problem+json"
        assert (await response.json())["detail"] == (
            "The room's ledger is closed, so the server can't serve."
        )


def test_the_shipped_app_has_only_healthz(tmp_path: Path) -> None:
    app = create_app(server_context(tmp_path))
    paths = {
        info.get("path") for resource in app.router.resources() for info in [resource.get_info()]
    }
    assert paths == {"/healthz"}
