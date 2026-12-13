"""origin_check.py: state changes and WebSockets only from the own origin or allowed ones."""

from pathlib import Path

import pytest
from aiohttp.test_utils import make_mocked_request

from horkos.server.middleware.origin_check import guarded, same_origin
from tests.server.kit import client_for, make_app


@pytest.mark.parametrize(
    ("origin", "same"),
    [
        ("HTTPS://Room.Example.org:443", "https://room.example.org"),
        ("http://room.example.org:80", "http://room.example.org"),
        ("https://room.example.org:8443", "https://room.example.org:8443"),
        ("null", "null"),
    ],
)
def test_an_origin_is_compared_without_case_or_default_port(origin: str, same: str) -> None:
    assert same_origin(origin) == same


@pytest.mark.asyncio
async def test_safe_methods_pass_from_anywhere(tmp_path: Path) -> None:
    # A cross-site GET can't change anything, and the browser won't let the page read the answer
    # without CORS headers, which the server never sends.
    async with client_for(make_app(tmp_path)) as client:
        for method in ("GET", "HEAD", "OPTIONS"):
            response = await client.request(
                method, "/test/echo", headers={"Origin": "https://evil.example"}
            )
            assert response.status == 200, method
            assert "Access-Control-Allow-Origin" not in response.headers


@pytest.mark.asyncio
async def test_every_state_changing_method_is_checked(tmp_path: Path) -> None:
    async with client_for(make_app(tmp_path)) as client:
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            foreign = await client.request(
                method, "/test/echo", headers={"Origin": "https://evil.example"}
            )
            null = await client.request(method, "/test/echo", headers={"Origin": "null"})
            own = await client.request(
                method, "/test/echo", headers={"Origin": f"http://127.0.0.1:{client.port}"}
            )
            assert (foreign.status, null.status, own.status) == (403, 403, 200), method


@pytest.mark.asyncio
async def test_cross_site_is_refused_even_with_the_servers_own_origin(tmp_path: Path) -> None:
    # A real browser never sends both; a request that does is refused, whatever the Origin.
    async with client_for(make_app(tmp_path)) as client:
        own = {"Origin": f"http://127.0.0.1:{client.port}", "Sec-Fetch-Site": "cross-site"}
        assert (await client.post("/test/echo", headers=own)).status == 403


@pytest.mark.asyncio
async def test_same_origin_and_same_site_fetch_metadata_pass(tmp_path: Path) -> None:
    async with client_for(make_app(tmp_path)) as client:
        for site in ("same-origin", "same-site", "none"):
            response = await client.post("/test/echo", headers={"Sec-Fetch-Site": site})
            assert response.status == 200, site


@pytest.mark.asyncio
async def test_the_origin_of_a_trusted_proxy_is_its_forwarded_host(tmp_path: Path) -> None:
    app = make_app(tmp_path, trusted_proxies=["127.0.0.1"], allowed_hosts=["room.example.org"])
    headers = {
        "X-Forwarded-Proto": "https",
        "X-Forwarded-Host": "room.example.org",
        "Origin": "https://room.example.org",
    }
    async with client_for(app) as client:
        response = await client.post("/test/echo", headers=headers)
    assert response.status == 200


@pytest.mark.parametrize(
    ("method", "upgrade", "checked"),
    [
        ("GET", "websocket", True),
        ("GET", "WebSocket", True),
        ("POST", "", True),
        ("GET", "", False),
        ("GET", "h2c", False),
    ],
)
def test_a_websocket_upgrade_is_guarded_whatever_its_method(
    method: str, upgrade: str, checked: bool
) -> None:
    headers = {"Upgrade": upgrade} if upgrade else {}
    assert guarded(make_mocked_request(method, "/", headers=headers)) is checked
