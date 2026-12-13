"""--current on show and export: events upcast to their type's latest version, with the version
on disk beside it, through fake upcasters. And the viewing commands on an older ledger."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.ledger import LedgerStore, NewEvent, Upcasters
from tests.ledger.migrations.fakes import make_v1_ledger, use_fake_versions
from tests.ledger.upcasting_fakes import FAKE_UPCASTERS

runner = CliRunner()


@pytest.fixture
def upcasters(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("horkos.ledger.upcasters.SHIPPED", FAKE_UPCASTERS)


@pytest.mark.usefixtures("ledger", "upcasters")
def test_show_as_recorded_and_current() -> None:
    recorded = runner.invoke(app, ["ledger", "show", "1"]).stdout.splitlines()
    assert "Version   1" in recorded
    assert '  "title": "Café"' in recorded
    current = runner.invoke(app, ["ledger", "show", "1", "--current"]).stdout.splitlines()
    assert "Version   3, recorded as version 1" in current
    assert current[-5:] == ["{", '  "n": 1,', '  "name": "Café",', '  "tags": []', "}"]
    other = runner.invoke(app, ["ledger", "show", "2", "--current"]).stdout.splitlines()
    assert "Version   1" in other  # unit.queued has no upcasters.


@pytest.mark.usefixtures("ledger", "upcasters")
def test_show_current_json() -> None:
    document = json.loads(runner.invoke(app, ["ledger", "show", "1", "--current", "--json"]).stdout)
    event = document["event"]
    assert (event["version"], event["recorded_version"], event["payload"]["name"]) == (3, 1, "Café")
    plain = json.loads(runner.invoke(app, ["ledger", "show", "1", "--json"]).stdout)["event"]
    assert "recorded_version" not in plain


@pytest.mark.usefixtures("ledger", "upcasters")
def test_export_current() -> None:
    lines = runner.invoke(app, ["ledger", "export", "--current"]).stdout_bytes.splitlines()
    first = json.loads(lines[0])
    assert (first["version"], first["recorded_version"], first["payload"]) == (
        3,
        1,
        {"n": 1, "name": "Café", "tags": []},
    )
    assert json.loads(lines[1])["recorded_version"] == 1
    assert len(lines) == 7
    recorded = runner.invoke(app, ["ledger", "export"]).stdout_bytes.splitlines()
    assert "recorded_version" not in json.loads(recorded[0])


@pytest.mark.usefixtures("ledger")
def test_an_event_newer_than_horkos_knows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("horkos.ledger.upcasters.SHIPPED", Upcasters(()))
    with LedgerStore.open(Path("état") / "ledger.db") as store:
        store.append(NewEvent("room:R-1", "ask.created", "dana", {"n": 8}, version=2))
    shown = runner.invoke(app, ["ledger", "show", "8", "--current"])
    assert shown.exit_code == 1
    assert shown.stderr == (
        "error: Event 8 is ask.created version 2, and this Horkos knows it only up to version 1.\n"
        "fix: update Horkos: a newer one wrote this event.\n" + "code: ledger.event-too-new\n"
    )
    exported = runner.invoke(app, ["ledger", "export", "--current", "--output", "all.jsonl"])
    assert exported.exit_code == 1
    assert "Event 8 is ask.created version 2" in exported.stderr
    assert runner.invoke(app, ["ledger", "show", "8"]).exit_code == 0  # As recorded, it shows.


def test_the_viewing_commands_refuse_an_older_ledger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_fake_versions(monkeypatch)
    path = make_v1_ledger(tmp_path / "ledger.db", 3)
    for command in ("list", "show 1", "stats", "export"):
        result = runner.invoke(app, ["ledger", *command.split(), "--ledger", str(path)])
        assert result.exit_code == 1
        assert result.stderr == (
            f"error: This ledger is version 1, and this Horkos reads version 3: {path}.\n"
            "fix: run horkos ledger migrate, which backs it up first. Once the room server "
            "writes the ledger, it does the same when it starts.\n" + "code: ledger.older-version\n"
        )
