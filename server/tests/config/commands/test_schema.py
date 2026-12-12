"""horkos config schema: print the schema, or write it or the reference page."""

import json
from pathlib import Path

from typer.testing import CliRunner

from horkos.cli import app
from horkos.config import SCHEMA_URL, reference_page, schema_text

runner = CliRunner()


def test_it_prints_the_schema() -> None:
    result = runner.invoke(app, ["config", "schema"])
    assert result.exit_code == 0
    assert result.stdout == schema_text()
    assert json.loads(result.stdout)["$id"] == SCHEMA_URL


def test_it_writes_the_schema_and_the_reference_with_lf(tmp_path: Path) -> None:
    schema, page = tmp_path / "out" / "horkos.schema.json", tmp_path / "configuration.md"
    result = runner.invoke(
        app, ["config", "schema", "--output", str(schema), "--reference", str(page)]
    )
    assert result.exit_code == 0
    assert result.stdout == f"Wrote {schema} and {page}.\n"
    assert schema.read_bytes() == schema_text().encode("utf-8")
    assert page.read_bytes() == reference_page().encode("utf-8")
    assert b"\r" not in schema.read_bytes() + page.read_bytes()


def test_json_after_writing(tmp_path: Path) -> None:
    result = runner.invoke(app, ["config", "schema", "--json", "--output", "s.json"])
    document = json.loads(result.stdout)
    assert (document["ok"], document["summary"]) == (True, "Wrote s.json.")
