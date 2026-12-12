"""horkos ledger list: aligned lines newest first, filters, the next page, and --json."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.ledger.commands.filters import local_time
from tests.ledger.helpers import START

runner = CliRunner()


def test_newest_first_with_the_payload_cut_to_fit(
    ledger: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COLUMNS", "80")
    result = runner.invoke(app, ["ledger", "list"])
    assert result.exit_code == 0
    lines = result.stdout.splitlines()
    assert (
        lines[0]
        == f'· 7   {local_time(START + 3000)}  review.verdict  reviewer  room:R-1  {{"n":7}}'
    )
    assert (
        lines[6]
        == f"· 1   {local_time(START + 1000)}  ask.created     dana      room:R-1  "
        + '{"n":1,"title":"…'
    )
    assert all(len(line) <= 80 for line in lines)
    assert lines[-1] == "7 events, newest first."


def test_ascii_cut(ledger: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COLUMNS", "60")
    result = runner.invoke(app, ["ledger", "list", "--ascii", "--type", "ask.created"])
    assert result.stdout.splitlines()[0].endswith('room:R-1  {"n":1,"t...')
    assert result.stdout.startswith("[-] 1")


def test_a_page_then_the_next(ledger: Path) -> None:
    first = runner.invoke(app, ["ledger", "list", "--limit", "2", "--actor", "dana"])
    assert [line.split()[1] for line in first.stdout.splitlines()[:2]] == ["4", "3"]
    assert first.stdout.splitlines()[-1] == (
        "2 events, newest first. Run horkos ledger list --actor dana --limit 2 --before 3 "
        "for the next page."
    )
    second = runner.invoke(
        app, ["ledger", "list", "--actor", "dana", "--limit", "2", "--before", "3"]
    )
    assert [line.split()[1] for line in second.stdout.splitlines()[:2]] == ["2", "1"]
    assert second.stdout.splitlines()[-1] == "2 events, newest first."


@pytest.mark.parametrize(
    ("options", "seqs"),
    [
        (["--stream", "unit:U-7"], ["4", "3", "2"]),
        (["--type", "review."], ["7", "6", "5"]),
        (["--since", "2026-12-10T09:00:00.002Z"], ["7", "6", "5", "4", "3", "2"]),
        (["--until", "2026-12-10T10:00:00.002+01:00"], ["1"]),
        (["--since", "2027-01-01"], []),
    ],
)
def test_filters(ledger: Path, options: list[str], seqs: list[str]) -> None:
    result = runner.invoke(app, ["ledger", "list", "--json", *options])
    assert result.exit_code == 0, result.output
    assert [str(each["seq"]) for each in json.loads(result.stdout)["events"]] == seqs


def test_json(ledger: Path) -> None:
    result = runner.invoke(app, ["ledger", "list", "--json", "--limit", "1"])
    assert json.loads(result.stdout) == {
        "ledger": str(ledger),
        "events": [
            {
                "seq": 7,
                "time": "2026-12-10T09:00:00.003000Z",
                "stream": "room:R-1",
                "type": "review.verdict",
                "version": 1,
                "actor": "reviewer",
                "key": None,
                "payload": {"n": 7},
            }
        ],
        "cursor": 7,
    }


def test_nothing_matches(ledger: Path) -> None:
    result = runner.invoke(app, ["ledger", "list", "--actor", "planner"])
    assert (result.exit_code, result.stdout) == (0, "No events match.\n")


def test_an_empty_ledger(tmp_path: Path) -> None:
    from horkos.ledger import LedgerStore

    LedgerStore.create(tmp_path / "empty.db").close()
    result = runner.invoke(app, ["ledger", "list", "--ledger", "empty.db"])
    assert result.stdout == "The ledger is empty.\n"


@pytest.mark.parametrize(
    ("options", "message"),
    [
        (["--since", "last week"], "error: --since last week isn't a date or a time."),
        (["--type", "Ask"], "error: The type 'Ask' isn't a type or a prefix of one."),
        (["--follow", "--before", "3"], "error: --follow shows the newest events"),
    ],
)
def test_usage_errors(ledger: Path, options: list[str], message: str) -> None:
    result = runner.invoke(app, ["ledger", "list", *options])
    assert result.exit_code == 2
    assert result.stderr.startswith(message)
