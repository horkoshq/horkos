"""horkos ledger stats: the numbers, the top types, and --json."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.ledger import LedgerStore
from horkos.ledger.commands.filters import local_time
from horkos.ledger.commands.stats import file_size
from tests.ledger.helpers import START

runner = CliRunner()


def test_stats(ledger: Path) -> None:
    result = runner.invoke(app, ["ledger", "stats"])
    assert result.exit_code == 0
    lines = result.stdout.splitlines()
    assert lines[:4] == [
        f"Ledger   {ledger}",
        "Events   7",
        f"First    {local_time(START + 1000)}",
        f"Last     {local_time(START + 3000)}",
    ]
    assert lines[5:] == [
        "Schema   version 1",
        f"SQLite   {lines[6].split()[-1]}",
        "",
        "Top types, of 3",
        f"review.verdict   3  last {local_time(START + 3000)}",
        f"unit.queued      3  last {local_time(START + 2000)}",
        f"ask.created      1  last {local_time(START + 1000)}",
    ]


def test_json(ledger: Path) -> None:
    document = json.loads(runner.invoke(app, ["ledger", "stats", "--json"]).stdout)
    assert (document["count"], document["first_time"]) == (7, "2026-12-10T09:00:00.001000Z")
    assert document["types"][0] == {
        "type": "review.verdict",
        "count": 3,
        "first_time": "2026-12-10T09:00:00.003000Z",
        "last_time": "2026-12-10T09:00:00.003000Z",
    }
    assert document["user_version"] == 1


def test_an_empty_ledger(tmp_path: Path) -> None:
    LedgerStore.create(tmp_path / "empty.db").close()
    result = runner.invoke(app, ["ledger", "stats", "--ledger", "empty.db"])
    assert result.stdout.splitlines()[1:4] == [
        "Events   0",
        "First    none yet",
        "Last     none yet",
    ]
    document = json.loads(
        runner.invoke(app, ["ledger", "stats", "--ledger", "empty.db", "--json"]).stdout
    )
    assert (document["first_time"], document["types"]) == (None, [])


@pytest.mark.parametrize(
    ("size", "shown"),
    [(812, "812 bytes"), (49_152, "48.0 KiB"), (1_258_291, "1.2 MiB"), (2**50, "1024.0 TiB")],
)
def test_file_size(size: int, shown: str) -> None:
    assert file_size(size) == shown
