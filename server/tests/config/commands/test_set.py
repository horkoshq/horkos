"""horkos config set: the diff, the check of the whole file, the question, --yes, --json and
the exit codes."""

import json
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from horkos.cli import app
from tests.config.writer.files import CONFIG, replaced, write_config

runner = CliRunner()
PORT_DIFF = "\n".join(
    [
        "--- horkos.yaml (now)",
        "+++ horkos.yaml (after)",
        "@@ -18,7 +18,7 @@",
        " # The server the room runs on.",
        " server:",
        "   # The port it listens on.",
        "-  port: 8787  # The default.",
        "+  port: 8800  # The default.",
        " ",  # The blank line, as a line of context.
        "   # Who can reach it.",
        "   host: 127.0.0.1",
    ]
)


def run(*args: str, answer: str = "") -> Result:
    return runner.invoke(app, ["config", "set", *args], input=answer)


def terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make standard input a terminal, so set asks its question."""

    def is_tty(_: object) -> bool:
        return True

    monkeypatch.setattr(sys.modules["horkos.output.confirm"], "is_tty", is_tty)


def config_text(folder: Path) -> str:
    return (folder / "horkos.yaml").read_bytes().decode("utf-8")


def test_yes_shows_the_change_then_writes_it(tmp_path: Path) -> None:
    write_config(tmp_path)
    result = run("server.port", "8800", "--yes")
    assert result.exit_code == 0, result.output
    assert result.stdout == f"{PORT_DIFF}\n\nSet server.port to 8800 in horkos.yaml.\n"
    assert config_text(tmp_path) == replaced("port: 8787 ", "port: 8800 ")


def test_it_asks_first_in_a_terminal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    terminal(monkeypatch)
    write_config(tmp_path)
    result = run("server.port", "8800", answer="y\n")
    assert result.exit_code == 0, result.output
    assert "Apply this change to horkos.yaml? [y/N] " in result.stdout
    assert config_text(tmp_path) == replaced("port: 8787 ", "port: 8800 ")


@pytest.mark.parametrize("answer", ["\n", "n\n", ""])
def test_any_answer_but_yes_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: str
) -> None:
    terminal(monkeypatch)
    write_config(tmp_path)
    result = run("server.port", "8800", answer=answer)
    assert result.exit_code == 1
    assert result.stdout.endswith("Nothing was written: horkos.yaml is unchanged.\n")
    assert config_text(tmp_path) == CONFIG


def test_without_a_terminal_it_refuses_and_names_yes(tmp_path: Path) -> None:
    write_config(tmp_path)
    result = run("server.port", "8800", answer="y\n")
    assert result.exit_code == 4
    assert result.stderr.startswith(
        "error: this needs an answer from a terminal: Apply this change to horkos.yaml?\n"
        "fix: pass --yes"
    )
    assert config_text(tmp_path) == CONFIG


def test_an_edit_made_while_it_asks_is_never_overwritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_config(tmp_path)
    edited = CONFIG.replace("name: Acme ", "name: Acme Labs ")

    def someone_edits_then_yes(*_: object) -> bool:
        (tmp_path / "horkos.yaml").write_text(edited, encoding="utf-8", newline="")
        return True

    monkeypatch.setattr("horkos.output.writes.confirm", someone_edits_then_yes)
    result = run("server.port", "8800")
    assert result.exit_code == 1
    assert result.stderr == (
        "error: horkos.yaml changed since it was read.\nfix: Review the change again.\n"
        + "code: config.changed-since-read\n"
    )
    assert config_text(tmp_path) == edited


@pytest.mark.parametrize(
    ("value", "read"),
    [("true", True), ('"8800"', "8800"), ("0x22b8", 8888), ("~", None), ("8800 # A port.", 8800)],
)
def test_the_value_is_read_as_yaml_reads_it(tmp_path: Path, value: str, read: object) -> None:
    write_config(tmp_path)
    result = run("server.port", value, "--yes", "--json")
    assert json.loads(result.stdout)["edits"][0]["value"] == read


def test_text_in_quotes_stays_text(tmp_path: Path) -> None:
    write_config(tmp_path)
    result = run("server.port", '"8800"', "--yes")
    assert result.exit_code == 3
    assert "+  port: '8800'  # The default." in result.stdout
    assert "server.port" in result.stdout
    assert config_text(tmp_path) == CONFIG


def test_a_value_that_fails_the_checks_shows_the_problems_and_writes_nothing(
    tmp_path: Path,
) -> None:
    write_config(tmp_path)
    result = run("server.port", "80000", "--yes")
    assert result.exit_code == 3
    lines = result.stdout.splitlines()
    assert "+  port: 80000  # The default." in lines
    assert lines[-3:] == [
        "Problems",
        "✗ horkos.yaml:21:9   server.port",
        "    Must be at most 65535, got 80000.",
    ]
    assert result.stderr == (
        "error: with this change, horkos.yaml has 1 problem, so nothing was written.\n"
        "fix: correct each problem, then run the command again.\n"
        + "code: config.change-has-problems\n"
    )
    assert config_text(tmp_path) == CONFIG


def test_a_missing_section_is_added(tmp_path: Path) -> None:
    write_config(tmp_path)
    result = run("models.roles.reviewer.preset", "deep", "--yes")
    assert result.exit_code == 0, result.output
    assert config_text(tmp_path) == replaced(
        "    role: roles/reviewer.md\n",
        "    role: roles/reviewer.md\nmodels:\n  roles:\n    reviewer:\n      preset: deep\n",
    )


def test_a_value_already_set_is_left_alone(tmp_path: Path) -> None:
    write_config(tmp_path)
    result = run("server.port", "8787")
    assert result.exit_code == 0
    assert result.stdout == "server.port is already 8787 in horkos.yaml.\n"


def test_an_item_that_isnt_there_is_a_problem(tmp_path: Path) -> None:
    write_config(tmp_path)
    result = run("agents[2].model", "opus", "--yes")
    assert result.exit_code == 3
    assert "Can't set agents[2].model: agents has 1 item, so there's no agents[2]." in result.stdout
    assert config_text(tmp_path) == CONFIG


@pytest.mark.parametrize(
    ("args", "error", "code"),
    [
        (
            ("server.prot", "1"),
            "error: horkos.yaml has no key server.prot.\nfix: did you mean server.port? Run "
            "horkos config explain --defaults to list every key.\n",
            "config.no-such-key",
        ),
        (
            ("Server", "1"),
            "error: horkos.yaml has no key Server.\nfix: did you mean server? Run horkos config "
            "explain --defaults to list every key.\n",
            "config.no-such-key",
        ),
        (
            ("server", "1"),
            "error: server holds more than one value, and only a single value can be set here.\n"
            "fix: edit horkos.yaml to change server.\n",
            "config.cant-set-here",
        ),
        (
            ("agents[0]", "1"),
            "error: agents[0] holds more than one value, and only a single value can be set "
            "here.\nfix: edit horkos.yaml to change agents[0].\n",
            "config.cant-set-here",
        ),
        (
            ("server.port", "[8800]"),
            "error: Lists and mappings can't be set here.\nfix: edit horkos.yaml to change "
            "server.port.\n",
            "config.cant-set-here",
        ),
        (
            ("server.port", "'8800"),
            "error: '8800 isn't one value: A quote opened here is never closed. Add the closing "
            "quote.\nfix: put the value in quotes.\n",
            "config.cant-set-here",
        ),
        (
            ("version", "2"),
            "error: version changes only through horkos config migrate.\n",
            "config.cant-edit",
        ),
    ],
)
def test_a_setting_that_cant_be_set_here_is_a_usage_error(
    tmp_path: Path, args: tuple[str, ...], error: str, code: str
) -> None:
    write_config(tmp_path)
    result = run(*args, "--yes")
    assert result.exit_code == 2
    assert result.stderr == f"{error}code: {code}\n"
    assert config_text(tmp_path) == CONFIG


def test_config_names_the_file(tmp_path: Path) -> None:
    team = tmp_path / "team"
    team.mkdir()
    write_config(team)
    (team / "horkos.yaml").rename(team / "acme.yaml")
    result = run("server.port", "8800", "--config", "team/acme.yaml", "--yes")
    assert result.exit_code == 0, result.output
    assert result.stdout.endswith(f"Set server.port to 8800 in {Path('team', 'acme.yaml')}.\n")


def test_no_config_is_a_config_error(tmp_path: Path) -> None:
    result = run("server.port", "8800", "--config", "nowhere.yaml")
    assert result.exit_code == 3
    assert "The config path" in result.stdout


def test_json_reports_the_change_and_that_it_was_applied(tmp_path: Path) -> None:
    write_config(tmp_path)
    result = run("server.port", "8800", "--yes", "--json")
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {
        "ok": True,
        "file": "horkos.yaml",
        "edits": [{"kind": "set_value", "key": "server.port", "value": 8800}],
        "diff": PORT_DIFF,
        "problems": [],
        "applied": True,
    }


def test_json_reports_the_problems(tmp_path: Path) -> None:
    write_config(tmp_path)
    result = run("server.port", "70000", "--yes", "--json")
    assert result.exit_code == 3
    data = json.loads(result.stdout)
    assert (data["ok"], data["applied"]) == (False, False)
    assert [problem["key"] for problem in data["problems"]] == ["server.port"]
    assert data["error"] == "with this change, horkos.yaml has 1 problem, so nothing was written."


def test_json_needs_yes_to_write(tmp_path: Path) -> None:
    write_config(tmp_path)
    result = run("server.port", "8800", "--json")
    assert result.exit_code == 2
    data = json.loads(result.stdout)
    assert (data["ok"], data["applied"], data["error"]) == (
        False,
        False,
        "--json can't ask before writing.",
    )
    assert config_text(tmp_path) == CONFIG
