"""The room server's security tests: each test is one attack, named in its docstring, refused.

They run the real app, with its whole middleware chain, on a real loopback port.
"""

import os
import socket
import ssl
import sys
import tempfile
from pathlib import Path

import pytest
from aiohttp import ClientSession, UnixConnector, WSServerHandshakeError, web

from horkos.server import ServeError
from horkos.server.listeners import ListenPlan, check_loopback, start_listeners, tls_context
from tests.log_kit import Logs
from tests.server.kit import LEAK, VERSION, client_for, make_app, self_signed

HEALTH = "http://localhost/healthz"
POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes and sockets")
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
    "form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cache-Control": "no-store",
}


# Host and origin checks


@pytest.mark.asyncio
async def test_dns_rebinding_with_an_attackers_host_is_refused(tmp_path: Path) -> None:
    """DNS rebinding: a hostile page points evil.example at 127.0.0.1, so the browser sends
    Host: evil.example. The server doesn't answer to it."""
    async with client_for(make_app(tmp_path)) as client:
        response = await client.get("/healthz", headers={"Host": "evil.example"})
        assert response.status == 421
        assert (await response.json())["title"] == "Misdirected Request"


@pytest.mark.asyncio
async def test_the_right_name_on_the_wrong_port_is_refused(tmp_path: Path) -> None:
    """A request meant for another server on this machine, such as one rebinding sent to
    127.0.0.1 on another port, isn't answered."""
    async with client_for(make_app(tmp_path)) as client:
        assert client.port is not None
        wrong = (client.port % 65535) + 1
        response = await client.get("/healthz", headers={"Host": f"127.0.0.1:{wrong}"})
        assert response.status == 421


@pytest.mark.asyncio
async def test_dns_rebinding_through_a_trusted_loopback_proxy_is_refused(tmp_path: Path) -> None:
    """DNS rebinding with a forged X-Forwarded-Host: with 127.0.0.1 a trusted proxy, a rebound
    page, which is same-origin and so may set any header, names one of the server's own hosts."""
    async with client_for(make_app(tmp_path, trusted_proxies=["127.0.0.1"])) as client:
        own = f"127.0.0.1:{client.port}"
        forged = {"Host": "evil.example", "X-Forwarded-Host": own}
        assert (await client.get("/healthz", headers=forged)).status == 421
        forwarded = {"Host": own, "X-Forwarded-Host": "evil.example"}
        assert (await client.get("/healthz", headers=forwarded)).status == 421


@pytest.mark.asyncio
async def test_a_cross_site_post_with_a_foreign_origin_is_refused(tmp_path: Path) -> None:
    """Cross-site request forgery: a page on evil.example posts to the room."""
    async with client_for(make_app(tmp_path)) as client:
        response = await client.post("/test/echo", headers={"Origin": "https://evil.example"})
        assert response.status == 403


@pytest.mark.asyncio
async def test_a_post_marked_cross_site_with_no_origin_is_refused(tmp_path: Path) -> None:
    """Forgery from a browser that left Origin out: Sec-Fetch-Site still says cross-site."""
    async with client_for(make_app(tmp_path)) as client:
        response = await client.post("/test/echo", headers={"Sec-Fetch-Site": "cross-site"})
        assert response.status == 403


@pytest.mark.asyncio
async def test_a_websocket_from_a_foreign_origin_is_refused(tmp_path: Path) -> None:
    """Cross-site WebSocket hijacking: a page on evil.example opens the room's live socket."""
    async with client_for(make_app(tmp_path)) as client:
        with pytest.raises(WSServerHandshakeError) as caught:
            await client.ws_connect("/test/ws", origin="https://evil.example")
        assert caught.value.status == 403


@pytest.mark.asyncio
async def test_a_post_with_no_origin_and_no_fetch_metadata_passes(tmp_path: Path) -> None:
    """Not an attack: the CLI and scripts send neither header, and pass."""
    async with client_for(make_app(tmp_path)) as client:
        response = await client.post("/test/echo", data=b"{}")
        assert response.status == 200


@pytest.mark.asyncio
async def test_an_allowed_origin_passes(tmp_path: Path) -> None:
    """Not an attack: the origin the operator allowed, such as their proxy's, may post."""
    app = make_app(tmp_path, allowed_origins=["https://room.example.org"])
    async with client_for(app) as client:
        for site in ("same-site", "cross-site"):  # Allowed, even from another site.
            headers = {"Origin": "https://room.example.org", "Sec-Fetch-Site": site}
            assert (await client.post("/test/echo", headers=headers)).status == 200
        own = {"Origin": f"http://127.0.0.1:{client.port}"}
        assert (await client.post("/test/echo", headers=own)).status == 200


# Proxies and request ids


@pytest.mark.asyncio
async def test_forwarded_for_from_an_untrusted_peer_is_ignored(tmp_path: Path, logs: Logs) -> None:
    """Address spoofing: a client claims to be 203.0.113.7 to hide in the logs."""
    async with client_for(make_app(tmp_path)) as client:
        headers = {"X-Forwarded-For": "203.0.113.7", "X-Forwarded-Proto": "https"}
        seen = await (await client.get("/test/echo", headers=headers)).json()
    assert (seen["client"], seen["remote"], seen["scheme"]) == ("127.0.0.1", "127.0.0.1", "http")
    assert [line["fields"]["client"] for line in logs.events("request.completed")] == [  # pyright: ignore[reportIndexIssue]
        "127.0.0.1"
    ]


@pytest.mark.asyncio
async def test_forwarded_for_from_a_trusted_proxy_is_believed(tmp_path: Path, logs: Logs) -> None:
    """Not an attack: the operator's own proxy, at 127.0.0.1, says who the client is."""
    app = make_app(tmp_path, trusted_proxies=["127.0.0.1"], allowed_hosts=["room.example.org"])
    async with client_for(app) as client:
        headers = {
            "X-Forwarded-For": "198.51.100.1, 203.0.113.7",
            "X-Forwarded-Proto": "https",
            "X-Forwarded-Host": "room.example.org",
        }
        seen = await (await client.get("/test/echo", headers=headers)).json()
    assert seen == {
        "client": "203.0.113.7",
        "scheme": "https",
        "host": "room.example.org",
        "remote": "203.0.113.7",
        "size": 0,
    }
    assert [line["fields"]["client"] for line in logs.events("request.completed")] == [  # pyright: ignore[reportIndexIssue]
        "203.0.113.7"
    ]


@pytest.mark.asyncio
async def test_a_request_id_from_an_untrusted_peer_is_replaced(tmp_path: Path) -> None:
    """Log forgery: a client picks its own request id, to pass its lines off as another's."""
    async with client_for(make_app(tmp_path)) as client:
        response = await client.get("/healthz", headers={"X-Request-Id": "forged-id"})
        given = response.headers["X-Request-Id"]
    assert given != "forged-id"
    assert len(given) == 32
    assert int(given, 16) >= 0


# Limits, headers and errors


@pytest.mark.asyncio
async def test_an_oversized_body_is_refused(tmp_path: Path) -> None:
    """Memory exhaustion: a body over the limit, declared or sent in chunks."""
    async with client_for(make_app(tmp_path, max_request_bytes=1024)) as client:
        declared = await client.post("/test/echo", data=b"x" * 1025)
        assert declared.status == 413

        async def chunks():
            for _ in range(4):
                yield b"x" * 512

        streamed = await client.post("/test/echo", data=chunks())
        assert streamed.status == 413
        assert (await streamed.json())["detail"] == (
            "The request body is larger than this server takes."
        )


@pytest.mark.asyncio
async def test_every_response_carries_every_security_header(tmp_path: Path) -> None:
    """Clickjacking, sniffing, leaks through Referer, shared caches and the Server header, on
    every kind of response: served, refused, missing, wrong method and failed."""
    async with client_for(make_app(tmp_path, max_request_bytes=1024)) as client:
        responses = [
            await client.get("/healthz"),
            await client.get("/healthz", headers={"Host": "evil.example"}),
            await client.post("/test/echo", headers={"Origin": "https://evil.example"}),
            await client.post("/test/echo", data=b"x" * 2048),
            await client.get("/nothing"),
            await client.delete("/healthz"),
            await client.get("/test/boom"),
        ]
        socket_ = await client.ws_connect("/test/ws")
        await socket_.close()
    statuses = [response.status for response in responses]
    assert statuses == [200, 421, 403, 413, 404, 405, 500]
    for response in responses:
        for name, value in SECURITY_HEADERS.items():
            assert response.headers[name] == value, (response.status, name)
        assert "camera=()" in response.headers["Permissions-Policy"]
        assert "Server" not in response.headers
        assert "Strict-Transport-Security" not in response.headers
        assert "Access-Control-Allow-Origin" not in response.headers


@pytest.mark.asyncio
async def test_hsts_is_sent_only_over_tls(tmp_path: Path) -> None:
    """Downgrade: HSTS pins HTTPS, so it's sent over the server's own TLS and never over HTTP,
    where a browser would ignore it and an attacker could strip it."""
    cert, key = self_signed(tmp_path)
    async with client_for(make_app(tmp_path), ssl=tls_context(cert, key)) as client:
        response = await client.get("/healthz", ssl=False)
        assert response.headers["Strict-Transport-Security"] == "max-age=31536000"
        assert (
            response.headers["Content-Security-Policy"]
            == SECURITY_HEADERS["Content-Security-Policy"]
        )


@pytest.mark.asyncio
async def test_errors_hold_no_traceback_path_or_version(tmp_path: Path, logs: Logs) -> None:
    """Information leaks: an exception whose text holds a path and a version."""
    async with client_for(make_app(tmp_path)) as client:
        response = await client.get("/test/boom")
        text = await response.text()
        problem = await response.json()
    assert response.status == 500
    assert problem["detail"] == "Something went wrong on the server."
    assert problem["request_id"] == response.headers["X-Request-Id"]
    for leak in (LEAK, "/home/dana", VERSION, "Traceback", "RuntimeError", "aiohttp", "Python"):
        assert leak not in text
        assert all(leak not in value for value in response.headers.values())
    assert LEAK in logs.text  # The traceback goes to the log only.


@pytest.mark.asyncio
async def test_404_and_405_are_problem_details(tmp_path: Path) -> None:
    """Leaks through the framework's own error pages, which name it."""
    async with client_for(make_app(tmp_path)) as client:
        missing = await client.get("/admin")
        wrong = await client.post("/healthz")
        assert missing.content_type == wrong.content_type == "application/problem+json"
        assert (await missing.json())["status"] == 404
        assert (await wrong.json())["status"] == 405
        assert wrong.headers["Allow"] == "GET,HEAD"


# Logging


@pytest.mark.asyncio
async def test_logs_never_hold_a_query_header_body_or_cookie(tmp_path: Path, logs: Logs) -> None:
    """Secrets in logs: a token in the query string, a header, the body or a cookie."""
    async with client_for(make_app(tmp_path)) as client:
        await client.post(
            "/test/echo?token=QUERY-SECRET",
            data=b"BODY-SECRET",
            headers={"Authorization": "Bearer HEADER-SECRET", "Cookie": "session=COOKIE-SECRET"},
        )
        await client.get("/test/boom?token=QUERY-SECRET", headers={"X-Api": "HEADER-SECRET"})
    assert logs.lines()
    for secret in ("QUERY-SECRET", "HEADER-SECRET", "BODY-SECRET", "COOKIE-SECRET", "token="):
        assert secret not in logs.text


# Binding and files


@POSIX_ONLY
def test_a_tls_key_readable_by_others_is_refused(tmp_path: Path) -> None:
    """Key theft: another user on the machine reads the server's private key."""
    cert, key = self_signed(tmp_path)
    key.chmod(0o644)
    with pytest.raises(ServeError) as caught:
        tls_context(cert, key)
    assert caught.value.what == f"Other users can read the TLS private key {key}."
    assert caught.value.fix == f"run chmod 600 {key}, then retry."


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.20", "::"])  # noqa: S104
def test_a_non_loopback_host_is_refused(host: str) -> None:
    """Network exposure: binding where other machines can reach the room, which has no login."""
    with pytest.raises(ServeError) as caught:
        check_loopback(host)
    assert "proxy" in caught.value.fix
    assert "remote access" in caught.value.fix


@POSIX_ONLY
@pytest.mark.asyncio
async def test_the_socket_is_owner_only_and_a_live_one_is_not_removed() -> None:
    """Local access: another user connects to the socket, or a second server takes it over."""
    folder = Path(tempfile.mkdtemp(prefix="hk", dir="/tmp"))
    path = folder / "run" / "room.sock"
    runner = web.AppRunner(make_app(folder))
    await runner.setup()
    try:
        await start_listeners(runner, ListenPlan("127.0.0.1", 0, tcp=False, socket=path))
        assert oct(path.stat().st_mode & 0o777) == "0o600"
        assert oct(path.parent.stat().st_mode & 0o777) == "0o700"
        with pytest.raises(ServeError, match="already listening"):
            await start_listeners(runner, ListenPlan("127.0.0.1", 0, tcp=False, socket=path))
        assert path.is_socket()
        connector = UnixConnector(path=os.fspath(path))
        async with ClientSession(connector=connector) as session, session.get(HEALTH) as response:
            assert response.status == 200
    finally:
        await runner.cleanup()
    assert not path.exists() or not _answers(path)


def _answers(path: Path) -> bool:
    assert sys.platform != "win32"
    probe = socket.socket(socket.AF_UNIX)
    try:
        probe.connect(os.fspath(path))
    except OSError:
        return False
    finally:
        probe.close()
    return True


def test_tls_context_needs_tls_1_2_or_later(tmp_path: Path) -> None:
    cert, key = self_signed(tmp_path)
    assert tls_context(cert, key).minimum_version == ssl.TLSVersion.TLSv1_2
