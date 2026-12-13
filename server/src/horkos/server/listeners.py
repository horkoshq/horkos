"""Where the server listens: TCP on loopback, a Unix socket, TLS, and the checks on their files.

TCP binds a loopback address only: the config refuses any other host, and this checks again, so
no path around the loader opens the room to the network. The Unix socket, for a reverse proxy, is
created owner-only (0600), in a folder made owner-only (0700) when the server makes it, so only
the operator's user, and so the proxy run as it, can connect. A socket file left by a server that
died is removed only once nothing answers on it; a live one is never touched. TLS uses Python's
default server settings, TLS 1.2 or later, from files checked readable at start and never logged;
a private key that other users can read is refused. Source, checked 12 Dec 2026:
https://docs.python.org/3/library/ssl.html
"""

import errno
import os
import socket
import ssl
import stat
import sys
from dataclasses import dataclass
from pathlib import Path

from aiohttp import web

from horkos.config import LOOPBACK_HOSTS
from horkos.server.context import ServeError

PROXY_GUIDE = "https://horkoshq.github.io/horkos/guides/behind-a-proxy/"
MAX_SOCKET_PATH = 103  # The longest socket path, in bytes, both Linux (107) and macOS take.


@dataclass(frozen=True, slots=True)
class ListenPlan:
    """What to listen on: TCP on `host`:`port` when `tcp`, and the socket when it's set."""

    host: str
    port: int
    tcp: bool
    socket: Path | None = None
    tls: ssl.SSLContext | None = None


def check_loopback(host: str) -> None:
    if host not in LOOPBACK_HOSTS:
        raise ServeError(
            f"{host} isn't a loopback address, and the server listens on this machine only.",
            f"use 127.0.0.1, ::1 or localhost. To reach the room from elsewhere, put it behind "
            f"your own proxy: {PROXY_GUIDE}. Direct network access waits for a decision on "
            "remote access.",
            code="server.not-loopback",
        )


def tls_context(cert: Path, key: Path) -> ssl.SSLContext:
    """A server context for `cert` and `key`, TLS 1.2 or later."""
    for name, path in (("certificate", cert), ("private key", key)):
        try:
            path.open("rb").close()
        except OSError as error:
            what = f"Can't read the TLS {name} file {path}: {error.strerror or error}."
            raise ServeError(what, "check the path.", code="server.bad-tls") from error
    if sys.platform != "win32" and stat.S_IMODE(key.stat().st_mode) & 0o077:
        raise ServeError(
            f"Other users can read the TLS private key {key}.",
            f"run chmod 600 {key}, then retry.",
            code="server.bad-tls",
        )
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        context.load_cert_chain(cert, key)
    except (ssl.SSLError, ValueError) as error:
        raise ServeError(
            "The TLS certificate and private key can't be loaded together.",
            "set server.tls.cert to a PEM certificate and server.tls.key to its PEM private key.",
            code="server.bad-tls",
        ) from error
    return context


def prepare_socket(path: Path) -> None:
    """Make the socket's folder if it's missing, and remove a stale socket at `path`."""
    if sys.platform == "win32":  # pragma: no cover - Windows only
        raise ServeError(
            "Windows can't serve the room on a Unix socket.",
            "remove server.socket and --socket, and point your proxy at 127.0.0.1 instead.",
            code="server.bad-socket",
        )
    if len(os.fsencode(path)) > MAX_SOCKET_PATH:
        raise ServeError(
            f"The socket path {path} is too long for a Unix socket.",
            f"choose a path of at most {MAX_SOCKET_PATH} bytes for server.socket.",
            code="server.bad-socket",
        )
    if not path.parent.exists():
        path.parent.mkdir(parents=True)
        path.parent.chmod(0o700)
    if not path.exists():
        return
    if not stat.S_ISSOCK(path.stat().st_mode):
        raise ServeError(
            f"{path} is there and isn't a socket.",
            "choose another server.socket.",
            code="server.bad-socket",
        )
    probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        probe.settimeout(1)
        probe.connect(os.fspath(path))
    except OSError:
        path.unlink()  # Nothing answers: a server that stopped without cleaning up left it.
        return
    finally:
        probe.close()
    raise ServeError(
        f"Something is already listening on the socket {path}.",
        "stop the other server, or set server.socket to another path.",
        code="server.socket-in-use",
    )


def remove_socket(path: Path) -> None:
    """Remove the server's socket file, if it's still there."""
    if path.is_socket():
        path.unlink()


async def start_listeners(runner: web.AppRunner, plan: ListenPlan) -> tuple[str, ...]:
    """Start every listener in `plan` and return where each listens: a URL or a socket path."""
    where: list[str] = []
    if plan.socket is not None:
        prepare_socket(plan.socket)
        before = os.umask(0o177)  # Born owner-only: no moment when others can connect.
        try:
            await web.UnixSite(runner, os.fspath(plan.socket)).start()
        finally:
            os.umask(before)
        plan.socket.chmod(0o600)
        where.append(os.fspath(plan.socket))
    if plan.tcp:
        check_loopback(plan.host)
        site = web.TCPSite(runner, plan.host, plan.port, ssl_context=plan.tls)
        try:
            await site.start()
        except OSError as error:
            raise _bind_error(plan, error) from error
        # Each address bound, never the name asked for: localhost may be 127.0.0.1 and ::1, and
        # the CLI connects to exactly what server.json records (horkos.client), never a name.
        tcp: list[tuple[str, int]] = [each for each in runner.addresses if isinstance(each, tuple)]
        for host, port, *_ in tcp:
            name = f"[{host}]" if ":" in host else host
            url = f"{'https' if plan.tls else 'http'}://{name}:{port}"
            where.extend([url] if url not in where else [])
    return tuple(where)


def _bind_error(plan: ListenPlan, error: OSError) -> ServeError:
    if error.errno == errno.EADDRINUSE or getattr(error, "winerror", None) == 10048:
        return ServeError(
            f"Port {plan.port} on {plan.host} is in use.",
            "stop what's using it, or pick another port with --port or server.port (0 picks a "
            "free one).",
            code="server.port-in-use",
        )
    what = f"Can't listen on {plan.host} port {plan.port}: {error.strerror or error}."
    return ServeError(what, "check server.host and server.port.", code="server.cant-listen")
