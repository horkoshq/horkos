"""horkos ledger path: the file, for other tools, and --json."""

import json
from pathlib import Path

from typer.testing import CliRunner

from horkos.cli import app

runner = CliRunner()


def test_json(ledger: Path) -> None:
    result = runner.invoke(app, ["ledger", "path", "--json"])
    assert json.loads(result.stdout) == {"path": str(ledger), "exists": True}
    missing = runner.invoke(app, ["ledger", "path", "--ledger", "new.db", "--json"])
    assert json.loads(missing.stdout) == {"path": "new.db", "exists": False}
