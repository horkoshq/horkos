"""The chain's order around the access step: host and origin refusals come first, so they never
reveal whether a credential was right, and a valid token never gets past them."""

from pathlib import Path

import pytest

from tests.server.kit import client_for, make_app


@pytest.mark.asyncio
async def test_a_rebound_host_is_421_before_any_credential_is_checked(tmp_path: Path) -> None:
    """DNS rebinding with or without a guess: the answer is 421 either way, so a rebound page
    learns nothing about the token from the status."""
    async with client_for(make_app(tmp_path), token=False) as client:
        bare = await client.get("/test/echo", headers={"Host": "evil.example"})
        guess = await client.get("/test/echo", headers={"Host": "evil.example",
                                                        "Authorization": "Bearer x"})  # fmt: skip
    assert (bare.status, guess.status) == (421, 421)


@pytest.mark.asyncio
async def test_a_valid_token_with_a_bad_host_is_still_421(tmp_path: Path) -> None:
    """The token never opens a door the Host check shut."""
    async with client_for(make_app(tmp_path)) as client:
        response = await client.get("/test/echo", headers={"Host": "evil.example"})
    assert response.status == 421


@pytest.mark.asyncio
async def test_a_cross_site_post_is_403_before_any_credential_is_checked(tmp_path: Path) -> None:
    """Forgery from another site is refused whatever it carries, valid token included."""
    evil = {"Origin": "https://evil.example"}
    async with client_for(make_app(tmp_path), token=False) as stranger:
        assert (await stranger.post("/test/echo", headers=evil)).status == 403
    (tmp_path / "operator").mkdir()
    async with client_for(make_app(tmp_path / "operator")) as operator:
        assert (await operator.post("/test/echo", headers=evil)).status == 403
