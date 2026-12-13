"""limits.py: bodies over server.max_request_bytes get 413, declared or streamed."""

import io
from pathlib import Path

import pytest

from tests.server.kit import client_for, make_app


@pytest.mark.asyncio
async def test_a_body_at_the_limit_passes_and_one_byte_more_is_refused(tmp_path: Path) -> None:
    async with client_for(make_app(tmp_path, max_request_bytes=2048)) as client:
        at = await client.post("/test/echo", data=b"x" * 2048)
        over = await client.post("/test/echo", data=b"x" * 2049)
        assert (at.status, (await at.json())["size"]) == (200, 2048)
    assert over.status == 413
    assert over.content_type == "application/problem+json"


@pytest.mark.asyncio
async def test_the_default_limit_is_one_mebibyte(tmp_path: Path) -> None:
    async with client_for(make_app(tmp_path)) as client:
        at = await client.post("/test/echo", data=io.BytesIO(b"x" * 1048576))
        over = await client.post("/test/echo", data=io.BytesIO(b"x" * 1048577))
    assert (at.status, over.status) == (200, 413)
