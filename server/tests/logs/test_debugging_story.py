"""The debugging story, this unit's acceptance test: each test makes a real failure, then reads
only the log, as someone fixing it at 2 a.m. would. Each error record must say what failed (its
code, with the docs link), why (the cause chain), what it touched (affected), what Horkos did
(action) and what to do (fix); and `horkos logs --error <id>` must show it with what led up to it.
"""

import asyncio
import gc
import json
import socket
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from aiohttp import web
from typer.testing import CliRunner

from horkos.cli import app
from horkos.errors import lookup
from horkos.ledger import LedgerError, LedgerStore
from horkos.logs import loop_handler
from horkos.logs.reader import Line, Tally, error_of, read_all
from horkos.secrets import backends, keychain, require_secret
from tests.log_kit import LOGGED, Logs
from tests.secrets.kit import FAKE, FakeBackend
from tests.server.kit import client_for, make_app, write_config
from tests.server.test_stop_processes import room

runner = CliRunner()
OTHER_SECRET = "zz-other-value-7f3a2c1b9e"  # noqa: S105 - a test value, revealed on purpose.


def explained(state: Path, error_id: str, code: str) -> tuple[Line, str]:
    """The record of `error_id`, checked to answer every question, and what horkos logs --error
    prints for it."""
    found = [
        line for line in read_all(state / "logs", Tally()) if error_of(line).get("id") == error_id
    ]
    assert len(found) == 1, f"the error {error_id} is logged once"
    error = error_of(found[0])
    assert error["code"] == code
    assert error["docs"] == lookup(code).docs
    assert error["cause_chain"]
    for question in ("affected", "action", "fix", "traceback"):
        assert error[question], f"the record doesn't say its {question}"
    shown = runner.invoke(app, ["logs", "--ledger", str(state / "ledger.db"), "--error", error_id])
    assert shown.exit_code == 0, shown.output
    assert shown.stdout.startswith(f"Error {error_id}: {code}\n")
    assert "Before it: " in shown.stdout
    return found[0], shown.stdout


def shown_id(stderr: str, code: str) -> str:
    """The id the user saw, under the error and its fix."""
    ((shown_code, error_id),) = LOGGED.findall(stderr)
    assert shown_code == code
    return error_id


@pytest.fixture
def story(tmp_path: Path) -> Iterator[Logs]:
    """The pipeline at debug level, writing to a state folder's logs folder, as a server does."""
    found = Logs(tmp_path / "state" / "logs")
    yield found
    found.close()


async def chained(request: web.Request) -> web.Response:
    try:
        try:
            raise OSError(28, "No space left on device")
        except OSError as disk:
            raise LedgerError("The ledger can't be written.", code="ledger.cant-open") from disk
    except LedgerError as ledger:
        raise RuntimeError("The turn 4 of reviewer can't be recorded.") from ledger


async def needs_secret(request: web.Request) -> web.Response:
    require_secret("other-key").reveal()  # A secret it holds: it must reach no log either.
    require_secret("acme-key")
    return web.Response(text="never")


def story_app(state: Path) -> web.Application:
    found = make_app(state)
    found.router.add_get("/test/chained", chained)
    found.router.add_get("/test/needs-secret", needs_secret)
    return found


def test_a_second_server_on_the_same_state_folder(tmp_path: Path) -> None:
    with room(tmp_path) as (process, _, state):
        config = tmp_path / "horkos.yaml"
        second = runner.invoke(app, ["serve", "--config", str(config), "--port", "0"])
        assert second.exit_code == 4
        said = [each for each in second.stderr.splitlines() if not each.startswith("{")]
        assert said[0] == "error: Another Horkos server is already using this state folder."
        assert said[1].startswith(f"  Process {process.popen.pid} ")
        error_id = shown_id(second.stderr, "state.locked")
        line, shown = explained(state, error_id, "state.locked")
    fields = line["fields"]
    assert isinstance(fields, dict)
    assert f"Process {process.popen.pid} " in fields["detail"][0]  # pyright: ignore[reportUnknownMemberType]
    assert fields["holder"]["pid"] == process.popen.pid  # pyright: ignore[reportUnknownMemberType]
    assert error_of(line)["action"] == "stopped before it served any request"
    assert "server.starting" in shown.split("Before it: ")[1]


@pytest.mark.asyncio
async def test_a_request_whose_handler_raises(tmp_path: Path, story: Logs) -> None:
    state = tmp_path / "state"
    async with client_for(story_app(state)) as client:
        response = await client.get("/test/boom")
        problem = await response.json()
    request_id = response.headers["X-Request-Id"]
    assert response.status == 500
    assert problem["detail"] == "Something went wrong on the server."
    assert problem["code"] == "internal.unexpected"
    story.flush()
    line, shown = explained(state, problem["error_id"], "internal.unexpected")
    assert line["context"] == {"request_id": request_id}
    assert problem["request_id"] == request_id
    assert error_of(line)["affected"] == "the request GET /test/boom"
    assert "RuntimeError" in str(error_of(line)["traceback"])
    before = shown.split("Before it: ")[1]
    assert "GET /test/boom arrived" in before  # request.started, at debug level.


def test_a_ledger_from_a_newer_horkos(tmp_path: Path) -> None:
    config = write_config(tmp_path)
    ledger = tmp_path / "state" / "ledger.db"
    ledger.parent.mkdir()
    LedgerStore.create(ledger).close()
    with sqlite3.connect(ledger) as connection:
        connection.execute("PRAGMA user_version = 99")
    connection.close()
    result = runner.invoke(app, ["serve", "--config", str(config), "--port", "0"])
    assert result.exit_code == 1
    error_id = shown_id(result.stderr, "ledger.newer-version")
    line, _ = explained(tmp_path / "state", error_id, "ledger.newer-version")
    assert "from a newer Horkos" in str(line["message"])
    assert "update Horkos" in str(error_of(line)["fix"])


@pytest.mark.asyncio
async def test_a_missing_secret(
    tmp_path: Path, story: Logs, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(keychain, "ALLOWED", {})
    monkeypatch.setattr(backends, "ALLOWED", {})
    monkeypatch.setitem(backends.ADMITTED_FOR_TESTS, FAKE, FakeBackend)
    monkeypatch.setenv("HORKOS_SECRET_OTHER_KEY", OTHER_SECRET)
    state = tmp_path / "state"
    async with client_for(story_app(state)) as client:
        problem = await (await client.get("/test/needs-secret")).json()
    story.flush()
    line, _ = explained(state, problem["error_id"], "secrets.missing")
    assert line["message"] == "The secret acme-key isn't set."
    assert error_of(line)["fix"] == (
        "run horkos secret set acme-key, or set HORKOS_SECRET_ACME_KEY on a server."
    )
    written = "".join(path.read_text(encoding="utf-8") for path in (state / "logs").iterdir())
    assert OTHER_SECRET not in written
    assert OTHER_SECRET not in story.text


def test_a_port_in_use(tmp_path: Path) -> None:
    taken = socket.socket()
    taken.bind(("127.0.0.1", 0))
    taken.listen()
    port = taken.getsockname()[1]
    try:
        result = runner.invoke(
            app, ["serve", "--config", str(write_config(tmp_path)), "--port", str(port)]
        )
    finally:
        taken.close()
    assert result.exit_code == 3
    error_id = shown_id(result.stderr, "server.port-in-use")
    line, shown = explained(tmp_path / "state", error_id, "server.port-in-use")
    assert line["message"] == f"Port {port} on 127.0.0.1 is in use."
    assert "pick another port with --port or server.port" in str(error_of(line)["fix"])
    assert "server.starting" in shown.split("Before it: ")[1]
    assert "server.stopped" not in shown  # It never started, so it never stopped "in order".


@pytest.mark.asyncio
async def test_an_exception_chained_three_deep(tmp_path: Path, story: Logs) -> None:
    state = tmp_path / "state"
    async with client_for(story_app(state)) as client:
        problem = await (await client.get("/test/chained")).json()
    story.flush()
    line, shown = explained(state, problem["error_id"], "internal.unexpected")
    chain = error_of(line)["cause_chain"]
    assert [(link["type"], link["message"]) for link in chain] == [  # pyright: ignore[reportUnknownVariableType, reportGeneralTypeIssues]
        ("RuntimeError", "The turn 4 of reviewer can't be recorded."),
        ("horkos.ledger.errors.LedgerError", "The ledger can't be written."),
        ("OSError", "[Errno 28] No space left on device"),
    ]
    assert "Caused by 2" in shown
    assert "OSError: [Errno 28] No space left on device" in shown


@pytest.mark.asyncio
async def test_an_unhandled_exception_in_a_background_task(tmp_path: Path, story: Logs) -> None:
    """The loop's handler logs it critical and asks for the stop; the record is in the file at
    once, before anything else flushes it, so a process that dies next still leaves it."""
    stops: list[str] = []
    asyncio.get_running_loop().set_exception_handler(loop_handler(stops.append))

    async def sync_the_ledger() -> None:
        raise ConnectionResetError("The peer reset the connection.")

    asyncio.get_running_loop().create_task(
        sync_the_ledger(), name="ledger-sync"
    )  # Dropped: nobody awaits it.
    for _ in range(3):
        await asyncio.sleep(0)
    gc.collect()  # The task's last reference goes: asyncio reports what nobody retrieved.
    assert stops == ["task.crashed"]
    files = list((tmp_path / "state" / "logs").iterdir())
    written = [
        json.loads(each) for path in files for each in path.read_text(encoding="utf-8").splitlines()
    ]
    (line,) = [
        each for each in written if each["event"] == "task.crashed"
    ]  # Not flushed by the test.
    assert line["level"] == "critical"
    _, shown = explained(tmp_path / "state", line["error"]["id"], "internal.unexpected")
    assert error_of(line)["affected"] == "the task ledger-sync"
    assert error_of(line)["action"] == "stopping"
    assert "ConnectionResetError: The peer reset the connection." in shown
