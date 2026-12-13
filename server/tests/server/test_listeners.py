"""listeners.py: TCP on loopback, the Unix socket, TLS files, and the errors each one gives."""

import errno
import os
import shutil
import socket
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from aiohttp import web

from horkos.server import ServeError
from horkos.server.listeners import (
    MAX_SOCKET_PATH,
    PROXY_GUIDE,
    ListenPlan,
    check_loopback,
    prepare_socket,
    remove_socket,
    start_listeners,
    tls_context,
)
from tests.server.kit import make_app, self_signed

POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="Unix sockets and file modes")


@pytest.fixture
def short_folder() -> Iterator[Path]:
    """A folder with a short path, for sockets: macOS's temporary folders are too long."""
    folder = Path(tempfile.mkdtemp(prefix="hk", dir=None if sys.platform == "win32" else "/tmp"))  # noqa: S108
    yield folder
    shutil.rmtree(folder)


async def started(folder: Path, plan: ListenPlan) -> tuple[web.AppRunner, tuple[str, ...]]:
    runner = web.AppRunner(make_app(folder))
    await runner.setup()
    try:
        return runner, await start_listeners(runner, plan)
    except BaseException:
        await runner.cleanup()
        raise


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "localhost"])
def test_every_loopback_host_passes(host: str) -> None:
    check_loopback(host)


def test_a_network_host_is_refused_with_the_proxy_guide() -> None:
    with pytest.raises(ServeError) as caught:
        check_loopback("0.0.0.0")  # noqa: S104
    assert caught.value.what == (
        "0.0.0.0 isn't a loopback address, and the server listens on this machine only."
    )
    assert PROXY_GUIDE in caught.value.fix
    assert caught.value.fix.endswith("Direct network access waits for a decision on remote access.")


@pytest.mark.asyncio
async def test_port_0_listens_on_a_real_port_and_says_which(tmp_path: Path) -> None:
    runner, where = await started(tmp_path, ListenPlan("127.0.0.1", 0, tcp=True))
    try:
        (url,) = where
        port = int(url.rsplit(":", 1)[1])
        assert url == f"http://127.0.0.1:{port}"
        assert port > 0
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_an_ipv6_url_has_brackets_and_tls_makes_it_https(tmp_path: Path) -> None:
    cert, key = self_signed(tmp_path)
    try:
        runner, where = await started(
            tmp_path, ListenPlan("::1", 0, tcp=True, tls=tls_context(cert, key))
        )
    except ServeError:
        pytest.skip("no IPv6 loopback on this machine")
    await runner.cleanup()
    assert where[0].startswith("https://[::1]:")


@pytest.mark.asyncio
async def test_a_port_in_use_is_refused_with_the_fix(tmp_path: Path) -> None:
    taken = socket.socket()
    taken.bind(("127.0.0.1", 0))
    taken.listen()
    port = taken.getsockname()[1]
    try:
        with pytest.raises(ServeError) as caught:
            await started(tmp_path, ListenPlan("127.0.0.1", port, tcp=True))
    finally:
        taken.close()
    assert caught.value.what == f"Port {port} on 127.0.0.1 is in use."
    assert "0 picks a free one" in caught.value.fix


@pytest.mark.asyncio
async def test_another_bind_error_names_the_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def refused(self: web.TCPSite) -> None:
        raise OSError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(web.TCPSite, "start", refused)
    with pytest.raises(ServeError) as caught:
        await started(tmp_path, ListenPlan("127.0.0.1", 80, tcp=True))
    assert caught.value.what == "Can't listen on 127.0.0.1 port 80: Permission denied."
    assert caught.value.code == "server.cant-listen"
    assert isinstance(caught.value.__cause__, OSError)  # The chain keeps the system's own error.


def test_tls_files_must_be_readable(tmp_path: Path) -> None:
    cert, key = self_signed(tmp_path)
    with pytest.raises(ServeError) as caught:
        tls_context(tmp_path / "missing.pem", key)
    missing = tmp_path / "missing.pem"
    assert caught.value.what.startswith(f"Can't read the TLS certificate file {missing}: ")
    assert caught.value.code == "server.bad-tls"
    with pytest.raises(ServeError) as caught:
        tls_context(cert, tmp_path / "missing.key")
    assert caught.value.what.startswith("Can't read the TLS private key file")


def test_a_key_that_doesnt_match_is_refused_without_its_contents(tmp_path: Path) -> None:
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    cert, _ = self_signed(tmp_path / "one")
    _, other = self_signed(tmp_path / "two")
    with pytest.raises(ServeError) as caught:
        tls_context(cert, other)
    assert caught.value.what == "The TLS certificate and private key can't be loaded together."
    assert "PRIVATE KEY" not in caught.value.what + caught.value.fix


@POSIX_ONLY
@pytest.mark.asyncio
async def test_the_socket_folder_is_made_owner_only_and_an_existing_one_is_left(
    short_folder: Path,
) -> None:
    made = short_folder / "made" / "room.sock"
    runner, where = await started(short_folder, ListenPlan("127.0.0.1", 0, tcp=False, socket=made))
    await runner.cleanup()
    assert where == (os.fspath(made),)
    assert oct(made.parent.stat().st_mode & 0o777) == "0o700"
    existing = short_folder / "existing"
    existing.mkdir(mode=0o755)
    existing.chmod(0o755)
    prepare_socket(existing / "room.sock")
    assert oct(existing.stat().st_mode & 0o777) == "0o755"


@POSIX_ONLY
def test_a_stale_socket_is_removed(short_folder: Path) -> None:
    assert sys.platform != "win32"
    path = short_folder / "room.sock"
    dead = socket.socket(socket.AF_UNIX)
    dead.bind(os.fspath(path))
    dead.close()  # Bound but never listening: nothing answers, as after a crash.
    assert path.is_socket()
    prepare_socket(path)
    assert not path.exists()


@POSIX_ONLY
def test_a_file_that_isnt_a_socket_is_never_removed(short_folder: Path) -> None:
    path = short_folder / "room.sock"
    path.write_text("Acme notes\n", encoding="utf-8")
    with pytest.raises(ServeError, match="isn't a socket"):
        prepare_socket(path)
    assert path.read_text(encoding="utf-8") == "Acme notes\n"


@POSIX_ONLY
def test_a_socket_path_too_long_is_refused(short_folder: Path) -> None:
    path = short_folder / ("s" * MAX_SOCKET_PATH) / "room.sock"
    with pytest.raises(ServeError, match="too long for a Unix socket"):
        prepare_socket(path)


@POSIX_ONLY
@pytest.mark.asyncio
async def test_socket_and_tcp_together(short_folder: Path) -> None:
    path = short_folder / "room.sock"
    runner, where = await started(short_folder, ListenPlan("127.0.0.1", 0, tcp=True, socket=path))
    await runner.cleanup()
    remove_socket(path)
    remove_socket(path)  # Already gone: nothing to do.
    assert where[0] == os.fspath(path)
    assert where[1].startswith("http://127.0.0.1:")
    assert not path.exists()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_windows_refuses_a_socket_with_the_fix(tmp_path: Path) -> None:  # pragma: no cover
    with pytest.raises(ServeError) as caught:
        prepare_socket(tmp_path / "room.sock")
    assert caught.value.what == "Windows can't serve the room on a Unix socket."
    assert "127.0.0.1" in caught.value.fix
