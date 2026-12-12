"""horkos ledger export: JSON Lines to standard output or a file, with the filters."""

import json
from pathlib import Path

from typer.testing import CliRunner

from horkos.cli import app

runner = CliRunner()


def test_to_standard_output(ledger: Path) -> None:
    result = runner.invoke(app, ["ledger", "export", "--type", "unit.queued"])
    assert result.exit_code == 0
    lines = result.stdout_bytes.split(b"\n")
    assert [json.loads(line)["seq"] for line in lines[:-1]] == [2, 3, 4]
    assert b"\r" not in result.stdout_bytes


def test_to_a_file_twice_gives_the_same_bytes(ledger: Path, tmp_path: Path) -> None:
    first = runner.invoke(app, ["ledger", "export", "--output", "one.jsonl"])
    assert (first.exit_code, first.stdout) == (0, "Wrote 7 events to one.jsonl.\n")
    runner.invoke(app, ["ledger", "export", "--output", "two.jsonl"])
    one = (tmp_path / "one.jsonl").read_bytes()
    assert one == (tmp_path / "two.jsonl").read_bytes()
    assert '"title":"Café"'.encode() in one


def test_json_summary(ledger: Path) -> None:
    result = runner.invoke(
        app, ["ledger", "export", "--output", "a.jsonl", "--actor", "reviewer", "--json"]
    )
    document = json.loads(result.stdout)
    assert (document["ok"], document["events"], document["file"]) == (True, 3, "a.jsonl")
