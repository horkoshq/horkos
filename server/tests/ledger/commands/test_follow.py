"""horkos ledger list --follow: the latest events oldest first, then new ones, until Ctrl-C."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.ledger import LedgerStore
from horkos.ledger.commands import follow
from tests.ledger.helpers import event

runner = CliRunner()


def test_new_events_as_they_come(ledger: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    checks: list[float] = []

    def sleep(seconds: float) -> None:
        """Each second, the room records events; the third second, Ctrl-C."""
        checks.append(seconds)
        if len(checks) == 4:
            raise KeyboardInterrupt
        if len(checks) == 2:
            return  # A quiet second: nothing new.
        with LedgerStore.open(ledger) as store:
            store.append_many(
                [event(n, actor="planner") for n in range(len(checks) * 10, len(checks) * 10 + 2)]
            )
            store.append(event(99, actor="horkos"))  # Filtered out.

    monkeypatch.setattr(follow, "sleep", sleep)
    monkeypatch.setattr(follow, "MAX_PAGE", 1)  # New events come a page at a time.
    result = runner.invoke(
        app,
        [
            "ledger",
            "list",
            "--follow",
            "--limit",
            "2",
            "--json",
            "--actor",
            "planner",
            "--type",
            "ask.",
        ],
    )
    assert result.exit_code == 0
    assert [json.loads(line)["seq"] for line in result.stdout.splitlines()] == [8, 9, 11, 12]
    assert checks == [1.0, 1.0, 1.0, 1.0]


def test_follow_prints_lines(ledger: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupt(seconds: float) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(follow, "sleep", interrupt)
    result = runner.invoke(app, ["ledger", "list", "--follow", "--limit", "2"])
    assert [line.split()[1] for line in result.stdout.splitlines()] == ["6", "7"]


def test_follow_with_nothing_yet(ledger: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupt(seconds: float) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(follow, "sleep", interrupt)
    result = runner.invoke(app, ["ledger", "list", "--follow", "--actor", "planner"])
    assert (result.exit_code, result.stdout) == (0, "")
