"""proxy.py: forwarded headers believed from your proxies only, read from the right."""

from pathlib import Path

import pytest

from horkos.server.middleware.proxy import _address  # pyright: ignore[reportPrivateUsage]
from tests.server.kit import Client, client_for, make_app

BEHIND_A_PROXY = {
    "trusted_proxies": ["127.0.0.1", "10.0.0.0/8"],
    "allowed_hosts": ["room.example.org"],
}


async def seen(client: Client, **headers: str) -> dict[str, object]:
    return await (await client.get("/test/echo", headers=headers)).json()


@pytest.mark.parametrize(
    ("text", "address"),
    [
        ("203.0.113.7", "203.0.113.7"),
        (" 203.0.113.7:4711 ", "203.0.113.7"),
        ('"[2001:db8::1]:4711"', "2001:db8::1"),
        ("2001:db8::1", "2001:db8::1"),
        ("::ffff:203.0.113.7", "203.0.113.7"),
        ("unknown", None),
        ("_hidden", None),
    ],
)
def test_an_address_is_read_without_quotes_brackets_or_port(text: str, address: str | None) -> None:
    found = _address(text)
    assert (str(found) if found else None) == address


@pytest.mark.asyncio
async def test_the_client_is_the_last_address_that_isnt_a_proxy(tmp_path: Path) -> None:
    async with client_for(make_app(tmp_path, **BEHIND_A_PROXY)) as client:
        chain = await seen(client, **{"X-Forwarded-For": "6.6.6.6, 203.0.113.7, 10.1.2.3"})
        only_proxies = await seen(client, **{"X-Forwarded-For": "10.0.0.9, 10.1.2.3"})
        garbage = await seen(client, **{"X-Forwarded-For": "203.0.113.7, not-an-address"})
        single = await seen(client, **{"X-Forwarded-For": "6.6.6.6"})
    assert chain["client"] == "203.0.113.7"
    assert only_proxies["client"] == "10.0.0.9"
    assert garbage["client"] == "127.0.0.1"
    assert single["client"] == "6.6.6.6"


@pytest.mark.asyncio
async def test_forwarded_is_read_when_there_are_no_x_forwarded_headers(tmp_path: Path) -> None:
    forwarded = 'for=6.6.6.6, for="[2001:db8::1]:4711";proto=https;host=room.example.org'
    async with client_for(make_app(tmp_path, **BEHIND_A_PROXY)) as client:
        found = await seen(client, Forwarded=forwarded)
    assert (found["client"], found["scheme"], found["host"]) == (
        "2001:db8::1",
        "https",
        "room.example.org",
    )


@pytest.mark.asyncio
async def test_a_scheme_other_than_http_or_https_is_ignored(tmp_path: Path) -> None:
    async with client_for(make_app(tmp_path, **BEHIND_A_PROXY)) as client:
        found = await seen(client, **{"X-Forwarded-Proto": "javascript"})
    assert found["scheme"] == "http"
