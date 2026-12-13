"""request_id.py: a random id per request, kept from a trusted proxy only when it's plain."""

from pathlib import Path

import pytest

from horkos.server.middleware.request_id import PLAIN_ID, new_request_id
from tests.server.conftest import Logs
from tests.server.kit import client_for, make_app


def test_a_new_id_is_128_random_bits_in_hex() -> None:
    ids = {new_request_id() for _ in range(100)}
    assert len(ids) == 100
    assert all(len(each) == 32 and PLAIN_ID.fullmatch(each) for each in ids)


@pytest.mark.asyncio
async def test_a_trusted_proxys_plain_id_is_kept(tmp_path: Path) -> None:
    async with client_for(make_app(tmp_path, trusted_proxies=["127.0.0.1"])) as client:
        kept = await client.get("/healthz", headers={"X-Request-Id": "proxy-7f3a.1_b"})
        broken = await client.get("/healthz", headers={"X-Request-Id": "two\tparts"})
    assert kept.headers["X-Request-Id"] == "proxy-7f3a.1_b"
    assert len(broken.headers["X-Request-Id"]) == 32


@pytest.mark.asyncio
async def test_the_id_is_in_every_log_line_of_the_request(tmp_path: Path, logs: Logs) -> None:
    async with client_for(make_app(tmp_path)) as client:
        given = (await client.get("/test/boom")).headers["X-Request-Id"]
    lines = [
        line for line in logs.lines() if line["logger"] != "horkos.server" or "request_id" in line
    ]
    assert {line["request_id"] for line in lines} == {given}


@pytest.mark.asyncio
async def test_a_response_aiohttp_makes_before_the_chain_still_gets_the_headers(
    tmp_path: Path,
) -> None:
    # aiohttp answers a bad Expect header itself, before any middleware runs: there is no
    # request id then, but the security headers are still added as the response is prepared.
    async with client_for(make_app(tmp_path)) as client:
        response = await client.post("/test/echo", headers={"Expect": "something-else"})
    assert response.status == 417
    assert "X-Request-Id" not in response.headers
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "Server" not in response.headers
