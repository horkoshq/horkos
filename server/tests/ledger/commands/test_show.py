"""horkos ledger show: one event in full, --json, and a seq that isn't there."""

import json
from pathlib import Path

from typer.testing import CliRunner

from horkos.cli import app
from horkos.ledger.commands.filters import local_time
from tests.ledger.helpers import START

runner = CliRunner()


def test_one_event(ledger: Path) -> None:
    result = runner.invoke(app, ["ledger", "show", "1"])
    assert result.exit_code == 0
    assert result.stdout.splitlines() == [
        "Seq       1",
        f"Time      {local_time(START + 1000)}  (2026-12-10T09:00:00.001000Z)",
        "Stream    room:R-1",
        "Type      ask.created",
        "Version   1",
        "Actor     dana",
        "Key       ask-1",
        "",
        "Payload",
        "{",
        '  "n": 1,',
        '  "title": "Café"',
        "}",
    ]


def test_json(ledger: Path) -> None:
    result = runner.invoke(app, ["ledger", "show", "2", "--json"])
    document = json.loads(result.stdout)
    assert document["ledger"] == str(ledger)
    assert (document["event"]["seq"], document["event"]["key"]) == (2, None)


def test_no_such_event(ledger: Path) -> None:
    result = runner.invoke(app, ["ledger", "show", "99"])
    assert result.exit_code == 1
    assert result.stderr == (
        f"error: There's no event 99 in {ledger}.\n"
        "fix: run horkos ledger list to see the events and their seqs.\n"
        + "code: ledger.no-such-event\n"
    )
