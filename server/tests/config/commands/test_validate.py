"""horkos config validate: the summary, the problems, --json and the exit codes."""

import json
from pathlib import Path

from typer.testing import CliRunner

from horkos.cli import app
from tests.config.loader.files import MINIMAL, write

runner = CliRunner()
BROKEN = MINIMAL.replace("handle: dana", "handle: Dana").replace(
    "roles/reviewer.md", "roles\\reviewer.md"
)


def test_a_valid_file(tmp_path: Path) -> None:
    write(tmp_path, MINIMAL)
    result = runner.invoke(app, ["config", "validate"])
    assert result.exit_code == 0
    assert result.stdout == (
        "✓ horkos.yaml   1 agent, engine claude-code\n\nhorkos.yaml is valid.\n"
    )


def test_every_problem_compiler_style_then_a_summary(tmp_path: Path) -> None:
    write(tmp_path, BROKEN)
    result = runner.invoke(app, ["config", "validate"], env={"HORKOS_SERVER__PORT": "80000"})
    assert result.exit_code == 3
    assert result.stdout.splitlines() == [
        "✗ horkos.yaml:6:11      operator.handle",
        "    Dana isn't a valid id. Use lowercase letters, digits and single hyphens, starting "
        "with a letter, such as dana or reviewer-2.",
        "✗ horkos.yaml:11:11     agents[0].role",
        "    roles\\reviewer.md uses backslashes. Use forward slashes, such as roles/reviewer.md, "
        "so the config works on every system.",
        "✗ HORKOS_SERVER__PORT   server.port",
        "    Must be at most 65535, got 80000.",
    ]
    assert result.stderr == (
        "error: 3 problems in horkos.yaml.\n"
        "fix: correct each problem, then run horkos config validate again.\n"
    )


def test_a_problem_with_a_fix_shows_it_under_the_problem(tmp_path: Path) -> None:
    write(tmp_path, MINIMAL + "serve:\n  port: 8800\n")
    result = runner.invoke(app, ["config", "validate"])
    assert result.exit_code == 3
    assert result.stdout.splitlines()[1:] == [
        "    horkos.yaml has no section serve.",
        "    fix: Did you mean server? Rename it, or remove it.",
    ]
    assert result.stderr.startswith("error: 1 problem in horkos.yaml.\n")


def test_no_file_found() -> None:
    result = runner.invoke(app, ["config", "validate"])
    assert result.exit_code == 3
    assert result.stdout.startswith("✗ No horkos.yaml found. Looked in ")
    assert result.stderr.startswith("error: The config couldn't be loaded.\n")


def test_the_config_option_names_the_file(tmp_path: Path) -> None:
    (tmp_path / "team").mkdir()
    write(tmp_path / "team", MINIMAL)
    result = runner.invoke(app, ["config", "validate", "--config", "team/horkos.yaml"])
    assert result.exit_code == 0
    assert "team" in result.stdout.splitlines()[0]


def test_json_when_valid(tmp_path: Path) -> None:
    write(tmp_path, MINIMAL)
    result = runner.invoke(app, ["config", "validate", "--json"])
    assert result.exit_code == 0
    assert json.loads(result.stdout) == {
        "ok": True,
        "file": "horkos.yaml",
        "problems": [],
        "agents": 1,
        "engine": "claude-code",
    }


def test_json_lists_every_problem(tmp_path: Path) -> None:
    write(tmp_path, BROKEN)
    result = runner.invoke(
        app, ["--json", "config", "validate"], env={"HORKOS_SERVER__PORT": "70000"}
    )
    assert result.exit_code == 3
    document = json.loads(result.stdout)
    assert (document["ok"], document["file"]) == (False, "horkos.yaml")
    assert document["problems"][0] == {
        "code": "identifier",
        "key": "operator.handle",
        "source": {"kind": "file", "path": "horkos.yaml", "line": 6, "column": 11, "name": ""},
        "message": "Dana isn't a valid id. Use lowercase letters, digits and single hyphens, "
        "starting with a letter, such as dana or reviewer-2.",
        "fix": None,
    }
    assert document["problems"][2]["source"] == {
        "kind": "environment",
        "path": None,
        "line": 0,
        "column": 0,
        "name": "HORKOS_SERVER__PORT",
    }
    assert result.stderr == ""


def test_json_with_no_file() -> None:
    result = runner.invoke(app, ["config", "validate", "--json"])
    document = json.loads(result.stdout)
    assert (document["file"], document["problems"][0]["source"]) == (None, None)
    assert document["problems"][0]["code"] == "config_not_found"


def test_a_long_fix_wraps_under_its_own_text(tmp_path: Path) -> None:
    result = runner.invoke(app, ["config", "validate"], env={"COLUMNS": "60"})
    lines = result.stdout.splitlines()
    fix = next(index for index, line in enumerate(lines) if line.startswith("    fix: "))
    assert lines[fix + 1].startswith("         ")
    assert all(len(line) <= 60 for line in lines if " " in line.strip())


def test_problems_in_horkos_yaml_and_its_script_name_both(tmp_path: Path) -> None:
    text = MINIMAL.replace("handle: dana", "handle: Dana")
    write(tmp_path, text + "engine:\n  kind: fake\n  script: fake.yaml\n")
    (tmp_path / "fake.yaml").write_text("default:\n  - shout: hi\n", encoding="utf-8")
    result = runner.invoke(app, ["config", "validate"])
    assert result.exit_code == 3
    assert result.stderr.splitlines()[0] == "error: 2 problems in horkos.yaml and fake.yaml."
