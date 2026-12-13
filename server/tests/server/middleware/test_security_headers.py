"""security_headers.py: the policy, and the one hook that may add to it."""

from pathlib import Path

import pytest
from aiohttp import web

from horkos.server.middleware.security_headers import (
    BASE_CSP,
    CSP_SOURCES,
    LOCKED,
    content_security_policy,
    extend_csp,
)
from tests.server.kit import client_for, make_app

BASE = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"


def test_the_base_policy_is_the_specs() -> None:
    assert content_security_policy({}) == BASE
    assert set(LOCKED) <= set(BASE_CSP)


def test_extend_csp_adds_sources_after_a_directives_own() -> None:
    app = web.Application()
    extend_csp(app, "default-src", "https://cdn.example.org")
    extend_csp(app, "connect-src", "'self'", "wss://room.example.org")
    extend_csp(app, "connect-src", "https://api.example.org")
    assert content_security_policy(app[CSP_SOURCES]) == (
        "default-src 'self' https://cdn.example.org; frame-ancestors 'none'; base-uri 'none'; "
        "form-action 'self'; connect-src 'self' wss://room.example.org https://api.example.org"
    )


@pytest.mark.parametrize(
    ("directive", "source"),
    [
        ("frame-ancestors", "https://room.example.org"),
        ("base-uri", "'self'"),
        ("script-src", "*"),
        ("script-src", " * "),
        ("script-src", "'unsafe-eval'"),
    ],
)
def test_extend_csp_refuses_what_would_weaken_the_policy(directive: str, source: str) -> None:
    with pytest.raises(ValueError, match="would weaken the policy"):
        extend_csp(web.Application(), directive, source)


@pytest.mark.asyncio
async def test_the_extended_policy_is_served(tmp_path: Path) -> None:
    app = make_app(tmp_path)
    extend_csp(app, "img-src", "'self'", "data:")
    async with client_for(app) as client:
        response = await client.get("/healthz")
    assert response.headers["Content-Security-Policy"] == f"{BASE}; img-src 'self' data:"
