"""No credential ever leaks: values made at run time, used every way the room uses them, are
searched for in every log file, the console, each problem body, each --json document, server.json
and a backup archive. The one place a value may appear is horkos open's own link, which holds the
sign-in code and nothing else."""

import json
import shutil
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.access import ACCESS_TOKEN, read_token, write_token
from horkos.cli import app
from tests.access.live import live_room
from tests.backups.kit import backup, build, members
from tests.log_kit import Logs

runner = CliRunner()


def no_browser(link: str) -> bool:
    return False


def call(url: str, method: str = "GET", token: str = "", body: bytes | None = None) -> str:
    """The response body of a request, whatever its status."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    request = urllib.request.Request(url, data=body, method=method, headers=headers)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            return response.read().decode()
    except urllib.error.HTTPError as error:
        return error.read().decode()


def test_no_credential_reaches_a_log_an_answer_a_document_or_a_backup(
    tmp_path: Path, logs: Logs, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("horkos.access.commands.open_browser", no_browser)
    outputs: list[str] = []
    with live_room(tmp_path / "room") as room:
        config, url, first = str(room.config), room.url, room.token

        def horkos(*args: str) -> str:
            result = runner.invoke(app, [*args, "--config", config])
            return result.stdout + result.stderr

        opened = json.loads(horkos("open", "--json"))
        link = opened["link"]
        code = link.split("#code=")[1]
        signed_in = json.loads(call(f"{url}/api/auth/session", "POST",
                                    body=json.dumps({"code": code}).encode()))  # fmt: skip
        session = signed_in["session"]
        outputs += [
            horkos("token", "check"), horkos("token", "check", "--json"),
            horkos("token", "path"), horkos("open", "--print").replace(code, ""),
            call(f"{url}/api/auth/session", token=session),
            call(f"{url}/api/auth/session?access_token={first}"),  # In the URL: refused.
            call(f"{url}/{session}"),  # In the path: refused, the path logged masked.
            call(f"{url}/api/auth/session", "POST", body=json.dumps({"code": code}).encode()),
            call(f"{url}/api/auth/session", "DELETE", token=first),
            call(f"{url}/api/auth/sign-in-codes", "POST", token=session),
            horkos("token", "rotate", "--yes", "--json"),
            call(f"{url}/api/auth/session", token=first),  # The old token, after rotation.
            call(f"{url}/api/auth/session", token=session),
        ]  # fmt: skip
        rotated = read_token(room.folder)
        outputs.append((room.folder / "server.json").read_text(encoding="utf-8"))
        outputs += [horkos("open", "--print", "--json").split("#code=")[0]]
    values = {"token": first, "rotated token": rotated, "session": session, "code": code}
    logs.flush()
    files = b"".join(path.read_bytes() for path in logs.folder.rglob("*") if path.is_file())
    assert files, "the log files hold the run"
    for name, value in values.items():
        for index, text in enumerate(outputs):
            assert value not in text, f"the {name} in output {index}"
        assert value not in logs.text, f"the {name} on the console"
        assert value.encode() not in files, f"the {name} in a log file"
    assert "[secret]" in logs.text  # The path that held a session was logged masked.
    assert logs.events("auth.session_started")
    assert logs.events("auth.token_rotated")

    built = build(tmp_path / "backup")
    write_token(built.state, rotated)
    shutil.copytree(logs.folder, built.state / "logs", dirs_exist_ok=True)
    archive = backup(built, with_logs=True).path
    found = members(archive)
    assert ACCESS_TOKEN not in " ".join(info.name for info, _ in found)
    for name, value in values.items():
        assert all(value.encode() not in data for _, data in found), f"the {name} in a backup"
