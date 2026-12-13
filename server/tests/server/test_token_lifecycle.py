"""The token through the server's life: written before listening, new at every start, removed
after an orderly stop, and a leftover from a crash replaced by the next start."""

import signal
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from horkos.access import CantWriteToken, new_access_token, read_token, token_path, write_token
from horkos.output import ExitCode
from horkos.server import ServeError, ServeOptions, run_server
from horkos.state import StateLock, read_holder, running_server
from tests.server.kit import loaded_config

pytestmark = pytest.mark.usefixtures("logs")  # Puts the loggers back after run_server.


def status(url: str, token: str) -> int:
    request = urllib.request.Request(  # noqa: S310
        f"{url}/api/auth/session", headers={"Authorization": f"Bearer {token}"}
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


def serve_once(folder: Path, *, tried: tuple[str, ...] = ()) -> tuple[str, dict[str, int]]:
    """Run the server until one round of requests is done: its token, and the status each of
    `tried` and its own token got. Checks that the token file exists once server.json says where
    the server listens."""
    seen: dict[str, int] = {}
    tokens: list[str] = []

    def ready(where: tuple[str, ...]) -> None:
        holder = read_holder(folder / "state")
        assert holder is not None
        assert holder.listening == where
        tokens.append(read_token(folder / "state"))  # Readable by the time server.json says so.

        def client() -> None:
            for each in (*tried, tokens[0]):
                seen[each] = status(where[0], each)
            signal.raise_signal(signal.SIGINT)

        threading.Thread(target=client, daemon=True).start()

    run_server(loaded_config(folder, port=0), ServeOptions(log_format="json", on_ready=ready))
    return tokens[0], seen


def test_a_new_token_at_each_start_and_the_old_one_refused(tmp_path: Path) -> None:
    """A token copied while one server ran is useless after a restart."""
    first, seen = serve_once(tmp_path)
    assert seen == {first: 200}
    assert not token_path(tmp_path / "state").exists()  # Removed after an orderly stop.
    second, seen = serve_once(tmp_path, tried=(first,))
    assert second != first
    assert seen == {first: 401, second: 200}


def test_a_crash_leaves_a_file_the_next_start_replaces(tmp_path: Path) -> None:
    """A crash skips the removal. The leftover is harmless: no server accepts it."""
    (tmp_path / "state").mkdir()
    write_token(tmp_path / "state", stale := new_access_token())
    token, seen = serve_once(tmp_path, tried=(stale,))
    assert token != stale
    assert seen == {stale: 401, token: 200}


def test_the_server_wont_listen_without_its_token_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A token that can't be written, or isn't owner-only, stops the start before listening:
    exit 1, with the path and the reason, the ledger closed and the lock released."""

    def refuse(folder: Path, token: str) -> Path:
        raise CantWriteToken(f"Can't write the access token to {folder}: it's read-only.", "fix")

    listened: list[object] = []
    monkeypatch.setattr("horkos.server.access_token.write_token", refuse)
    with pytest.raises(ServeError) as caught:
        run_server(loaded_config(tmp_path, port=0),
                   ServeOptions(log_format="json", on_ready=listened.append))  # fmt: skip
    assert (caught.value.code, caught.value.exit_code) == ("auth.cant-write-token", ExitCode.FAILED)
    assert "it's read-only" in caught.value.what
    assert listened == []
    assert running_server(tmp_path / "state") is None
    StateLock.acquire(tmp_path / "state", "server").release()
