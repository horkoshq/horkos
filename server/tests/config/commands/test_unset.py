"""horkos config unset: the diff, the check of the whole file, an unset key, --json and the
exit codes. The question and --yes are set's, tested in test_set.py."""

import json
from pathlib import Path

from typer.testing import CliRunner, Result

from horkos.cli import app
from tests.config.writer.files import CONFIG, replaced, write_config

runner = CliRunner()


def run(*args: str) -> Result:
    return runner.invoke(app, ["config", "unset", *args])


def config_text(folder: Path) -> str:
    return (folder / "horkos.yaml").read_bytes().decode("utf-8")


def test_yes_removes_the_key_and_its_own_comments_only(tmp_path: Path) -> None:
    write_config(tmp_path)
    result = run("server.port", "--yes")
    assert result.exit_code == 0, result.output
    assert "-  # The port it listens on.\n-  port: 8787  # The default.\n" in result.stdout
    assert result.stdout.endswith("\n\nUnset server.port in horkos.yaml.\n")
    assert config_text(tmp_path) == replaced(
        "  # The port it listens on.\n  port: 8787  # The default.\n", ""
    )


def test_a_whole_section_can_be_removed(tmp_path: Path) -> None:
    write_config(tmp_path)
    result = run("server", "--yes")
    assert result.exit_code == 0, result.output
    assert "\nserver:" not in config_text(tmp_path)


def test_a_key_not_in_the_file_is_already_unset(tmp_path: Path) -> None:
    write_config(tmp_path)
    result = run("paths.state")
    assert result.exit_code == 0
    assert result.stdout == "paths.state is already unset in horkos.yaml.\n"


def test_a_required_key_fails_the_check_with_the_loaders_message(tmp_path: Path) -> None:
    write_config(tmp_path)
    result = run("project.name", "--yes")
    assert result.exit_code == 3
    # project is left empty, so it goes too, and the loader says what that breaks.
    assert "-project:\n-  name: Acme  # Shown in the header.\n" in result.stdout
    assert "    This section is required, but it's missing." in result.stdout
    assert config_text(tmp_path) == CONFIG


def test_a_list_item_is_a_usage_error(tmp_path: Path) -> None:
    write_config(tmp_path)
    result = run("agents[0]", "--yes")
    assert result.exit_code == 2
    assert result.stderr == (
        "error: agents[0] is an item of a list, and unset removes keys only.\n"
        "fix: edit horkos.yaml to remove it.\n" + "code: config.cant-set-here\n"
    )


def test_version_is_a_usage_error(tmp_path: Path) -> None:
    write_config(tmp_path)
    result = run("version", "--yes")
    assert result.exit_code == 2
    assert (
        result.stderr
        == "error: version changes only through horkos config migrate.\n"
        + "code: config.cant-edit\n"
    )


def test_json_reports_the_change(tmp_path: Path) -> None:
    write_config(tmp_path)
    result = run("server.host", "--yes", "--json")
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["edits"] == [{"kind": "delete_key", "key": "server.host"}]
    assert (data["ok"], data["applied"], data["problems"]) == (True, True, [])
    assert "-  host: 127.0.0.1" in data["diff"]
