"""horkos open and horkos token, against a live room. No browser is ever started: the tests stand
in for open_browser, and test_links.py covers it alone."""

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.access import read_token, token_path
from horkos.cli import app
from tests.access.live import Live, live_room

runner = CliRunner()
POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes")


@pytest.fixture
def room(tmp_path: Path) -> object:
    with live_room(tmp_path, allowed_hosts=["room.example.org"]) as live:
        yield live


@pytest.fixture
def browser(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The links a browser was asked to open; it opens none, as over SSH."""
    opened: list[str] = []

    def no_browser(link: str) -> bool:
        opened.append(link)
        return False

    monkeypatch.setattr("horkos.access.commands.open_browser", no_browser)
    return opened


def yes(link: str) -> bool:
    return True


def horkos(live: Live, *args: str) -> tuple[int, str, str]:
    result = runner.invoke(app, [*args, "--config", str(live.config)])
    return result.exit_code, result.stdout, result.stderr


def sign_in(link: str) -> int:
    """What the sign-in page does with a link: POST its code, as the page's script would."""
    base, code = link.split("/sign-in#code=")
    request = urllib.request.Request(  # noqa: S310
        f"{base}/api/auth/session", data=json.dumps({"code": code}).encode(), method="POST",
        headers={"Content-Type": "application/json"},
    )  # fmt: skip
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


def test_open_print_gives_a_link_that_signs_in_once(room: Live, browser: list[str]) -> None:
    """A printed link, pasted twice or replayed, makes one session only."""
    code, out, _ = horkos(room, "open", "--print")
    assert code == 0
    link = out.splitlines()[1].strip()
    assert link.startswith(f"{room.url}/sign-in#code=horkos_code_")
    assert "It works once, within 60 seconds." in out
    assert "nowhere else" in out
    assert browser == []  # --print never opens one.
    assert (sign_in(link), sign_in(link)) == (200, 400)
    assert len(room.sessions) == 1


def test_open_prints_the_link_when_no_browser_opens(room: Live, browser: list[str]) -> None:
    code, out, _ = horkos(room, "open")
    assert code == 0
    assert len(browser) == 1
    assert browser[0] in out


def test_open_says_when_it_opened_a_browser(room: Live, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("horkos.access.commands.open_browser", yes)
    code, out, _ = horkos(room, "open")
    assert code == 0
    assert out.startswith("Opened the sign-in page in your browser.")
    assert "horkos_code_" not in out


def test_open_json_returns_the_link(room: Live, browser: list[str]) -> None:
    code, out, _ = horkos(room, "open", "--json", "--url", "https://room.example.org")
    document = json.loads(out)
    assert code == 0
    assert document["link"].startswith("https://room.example.org/sign-in#code=horkos_code_")
    assert (document["opened"], document["expires_in"]) == (False, 60)


def test_a_url_outside_the_servers_names_is_refused_before_a_code(
    room: Live, browser: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A link for an address the room doesn't answer would hand a code to someone else."""
    made: list[str] = []
    real = room.sessions.issue_code
    monkeypatch.setattr(room.sessions, "issue_code", lambda: made.append("code") or real())
    code, _, err = horkos(room, "open", "--print", "--url", "https://evil.example")
    assert code == 1
    assert "isn't one of the server's names" in err
    assert "code: client.bad-url" in err
    assert made == []


def test_open_with_no_server_says_how_to_start_one(tmp_path: Path, browser: list[str]) -> None:
    from tests.server.kit import write_config

    config = write_config(tmp_path)
    result = runner.invoke(app, ["open", "--config", str(config)])
    assert result.exit_code == 1
    assert "No server runs for this project." in result.stderr
    assert "fix: start one with horkos serve." in result.stderr


def test_token_check_passes_step_by_step(room: Live) -> None:
    code, out, _ = horkos(room, "token", "check")
    assert code == 0
    assert f"listening on {room.url}" in out
    assert "readable by you alone" in out
    assert "the server took the token" in out
    assert "0 browser sessions open" in out
    code, out, _ = horkos(room, "token", "check", "--json")
    document = json.loads(out)
    assert (document["ok"], document["sessions"], document["listening"]) == (True, 0, [room.url])
    assert document["items"][2]["detail"] == "the server took the token"
    assert [each["step"] for each in document["items"]] == ["server", "token file", "accepted",
                                                             "sessions"]  # fmt: skip
    assert room.token not in out


@POSIX_ONLY
def test_token_check_names_the_step_that_failed(room: Live) -> None:
    token_path(room.folder).chmod(0o644)
    code, out, _ = horkos(room, "token", "check", "--json")
    document = json.loads(out)
    assert code == 1
    assert (document["failed_step"], document["code"]) == ("token file", "client.token-unsafe")
    assert "chmod 600" in document["fix"][0]
    token_path(room.folder).chmod(0o600)


def test_token_check_with_no_server_fails_at_the_first_step(tmp_path: Path) -> None:
    from tests.server.kit import write_config

    result = runner.invoke(app, ["token", "check", "--config", str(write_config(tmp_path))])
    assert result.exit_code == 1
    assert "The server step failed: No server runs for this project." in result.stderr


def test_token_rotate_signs_browsers_out_and_the_cli_follows(room: Live) -> None:
    room.sessions.start_session(room.sessions.issue_code())
    old = room.token
    code, out, _ = horkos(room, "token", "rotate", "--yes")
    assert code == 0
    assert "signed out 1 browser session(s)" in out
    assert "horkos open" in out
    assert read_token(room.folder) != old
    assert room.sessions.check(old).kind == "unknown"
    code, out, _ = horkos(room, "token", "check")  # The CLI reads the new token itself.
    assert code == 0
    code, out, _ = horkos(room, "token", "rotate", "--yes", "--json")
    assert json.loads(out) == {"command": "horkos token rotate", "ok": True, "sessions_ended": 0}


def test_token_rotate_asks_first(room: Live) -> None:
    """It signs every browser out, so a script must say --yes."""
    old = read_token(room.folder)
    code, _, err = horkos(room, "token", "rotate")
    assert code == 4
    assert "needs an answer from a terminal" in err
    code, out, _ = horkos(room, "token", "rotate", "--json")
    assert code == 2
    assert json.loads(out)["code"] == "input.needs-terminal"
    assert read_token(room.folder) == old


def test_token_path_prints_the_path_never_the_token(room: Live) -> None:
    code, out, _ = horkos(room, "token", "path")
    assert (code, out) == (0, f"{token_path(room.folder)}\n")
    code, out, _ = horkos(room, "token", "path", "--json")
    assert json.loads(out) == {"command": "horkos token path", "path": str(token_path(room.folder))}
    assert room.token not in out


def test_token_rotate_with_no_server_says_how_to_start_one(tmp_path: Path) -> None:
    from tests.server.kit import write_config

    result = runner.invoke(
        app, ["token", "rotate", "--yes", "--config", str(write_config(tmp_path))]
    )
    assert result.exit_code == 1
    assert "No server runs for this project." in result.stderr
