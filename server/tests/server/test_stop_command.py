"""stop_command.py: ask_to_stop() and horkos stop, with the server faked by a lock this test holds.
The proof that a pid is the server is in test_server_process.py, and real servers, stopped for
real, are in test_stop_processes.py."""

import json
import os
import socket
from dataclasses import replace
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.server import stop_command
from horkos.server.stop_command import CantAsk, ask, ask_to_stop
from horkos.state import SERVER, Holder, StateLock

runner = CliRunner()


def test_nothing_running(tmp_path: Path) -> None:
    assert ask_to_stop(tmp_path, 30).outcome == "not running"


def test_a_command_is_no_server(tmp_path: Path) -> None:
    with StateLock.acquire(tmp_path, "ledger migrate"), pytest.raises(CantAsk) as caught:
        ask_to_stop(tmp_path, 1)
    assert caught.value.what == (
        "The command horkos ledger migrate is using this state folder, not a server."
    )
    assert caught.value.fix == "wait for it to finish."


def test_a_server_on_another_host_is_left_alone() -> None:
    other = replace(Holder.now(SERVER), host="acme-elsewhere")
    with pytest.raises(CantAsk, match="runs on acme-elsewhere, not on this machine"):
        ask(other, Path())


@pytest.mark.parametrize(
    "pid", [-1, 0, 1, os.getpid()], ids=["negative", "zero", "init", "this process"]
)
def test_a_pid_that_cant_be_the_server_is_never_signalled(
    monkeypatch: pytest.MonkeyPatch, pid: int
) -> None:
    """0 and -1 would reach a process group or every process; 1 is init; this one is horkos stop."""
    sent: list[int] = []

    def kill(pid: int, number: int) -> None:
        sent.append(pid)

    monkeypatch.setattr(os, "kill", kill)
    with pytest.raises(CantAsk, match=f"server.json names process {pid}, which can't be"):
        ask(replace(Holder.now(SERVER), pid=pid), Path())
    assert sent == []


def _never_stops(monkeypatch: pytest.MonkeyPatch) -> list[Holder]:
    asked: list[Holder] = []

    def ask(holder: Holder, folder: Path) -> None:
        asked.append(holder)

    monkeypatch.setattr(stop_command, "ask", ask)
    return asked


def test_asked_without_waiting(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    asked = _never_stops(monkeypatch)
    with StateLock.acquire(tmp_path, SERVER) as lock:
        result = ask_to_stop(tmp_path, 0)
    assert (result.outcome, result.holder, asked) == ("asked", lock.holder, [lock.holder])


def test_still_stopping_after_the_wait(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _never_stops(monkeypatch)
    with StateLock.acquire(tmp_path, SERVER):
        assert ask_to_stop(tmp_path, 0.2, poll=0.05).outcome == "still stopping"


def test_the_command_still_stopping_says_how_to_end_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _never_stops(monkeypatch)
    with StateLock.acquire(tmp_path, SERVER) as lock:
        args = ["stop", "--ledger", str(tmp_path / "ledger.db"), "--wait", "0.2"]
        words = runner.invoke(app, args)
        document = json.loads(runner.invoke(app, [*args, "--json"]).stdout)
        asked = runner.invoke(app, ["stop", "--ledger", str(tmp_path / "ledger.db"), "--wait", "0"])
    pid = lock.holder.pid
    assert words.exit_code == 1
    assert words.stderr.startswith("error: Still stopping after 0.2 seconds.\nfix: wait for it")
    assert f"taskkill /F /PID {pid}" in words.stderr
    assert (document["ok"], document["outcome"], document["pid"]) == (False, "still stopping", pid)
    assert document["fix"][0].startswith("wait for it, or end process")
    assert (asked.exit_code, asked.stdout) == (0, f"Asked the server, process {pid}, to stop.\n")


def test_the_command_refused_for_a_server_elsewhere(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(socket, "gethostname", lambda: "acme-elsewhere")
    with StateLock.acquire(tmp_path, SERVER):
        monkeypatch.undo()
        result = runner.invoke(app, ["stop", "--ledger", str(tmp_path / "ledger.db"), "--json"])
    assert result.exit_code == 4
    assert json.loads(result.stdout)["fix"] == ["run horkos stop on acme-elsewhere."]
