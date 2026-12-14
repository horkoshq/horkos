"""horkos config explain: one key, every key, --defaults, --json and the errors."""

import json
from pathlib import Path

from typer.testing import CliRunner

from horkos.cli import app
from tests.config.loader.files import MINIMAL, write

runner = CliRunner()
CONFIG = MINIMAL + "server:\n  port: 8800\n"


def explain(*args: str, env: dict[str, str] | None = None) -> tuple[int, str, str]:
    result = runner.invoke(app, ["config", "explain", *args], env=env)
    return result.exit_code, result.stdout, result.stderr


def test_a_key_set_in_the_file(tmp_path: Path) -> None:
    write(tmp_path, CONFIG)
    code, out, _ = explain("server.port")
    assert code == 0
    assert out.splitlines() == [
        "Key           server.port",
        "Meaning       The port the server listens on, from 1 to 65535, or 0 to pick a free one.",
        "Type          whole number, 0 to 65535",
        "Default       8787",
        "Value         8800",
        "Source        horkos.yaml:14:3",
        "Environment   HORKOS_SERVER__PORT",
    ]


def test_each_source_kind(tmp_path: Path) -> None:
    write(tmp_path, CONFIG)
    assert "Source        default" in explain("server.host")[1]
    by_variable = explain("engine.auth", env={"HORKOS_ENGINE__AUTH": "api-key"})[1]
    assert "Value         api-key\nSource        HORKOS_ENGINE__AUTH\n" in by_variable
    assert "Only when     kind is claude-code" in by_variable
    assert "Source        horkos.yaml:11:5" in explain("agents[0].id")[1]


def test_a_key_in_a_list_shows_its_rules(tmp_path: Path) -> None:
    write(tmp_path, CONFIG)
    out = explain("agents[0].role")[1]
    assert out.startswith("Key           agents[0].role\n")
    assert "Rule          End the name in .md.\n" in out
    assert "Environment   not settable from the environment\n" in out


def test_a_key_of_another_engine_kind_is_not_used(tmp_path: Path) -> None:
    write(tmp_path, CONFIG + "engine:\n  kind: fake\n")
    code, out, _ = explain("engine.runtime")
    assert code == 0
    assert "Value         not used: it applies only when kind is claude-code\n" in out


def test_every_key_with_its_value_and_source(tmp_path: Path) -> None:
    write(tmp_path, CONFIG)
    code, out, _ = explain(env={"HORKOS_ENGINE__RUNTIME": "docker"})
    assert code == 0
    lines = out.splitlines()
    assert lines[0] == "version                       2                  horkos.yaml:1:1"
    assert lines[1] == "project.name                  Acme               horkos.yaml:3:3"
    assert "server.port                   8800               horkos.yaml:14:3" in lines
    assert "agents[0].name                reviewer           default" in lines
    assert "engine.runtime                docker             HORKOS_ENGINE__RUNTIME" in lines
    assert lines[-1] == "models.default.effort         null               default"


def test_a_section_lists_its_values(tmp_path: Path) -> None:
    write(tmp_path, CONFIG)
    out = explain("server")[1]
    assert out.startswith("Key        server\nMeaning    Where the room server listens.\n")
    assert out.endswith(
        "\nValues under server\n"
        "server.host                 127.0.0.1  default\n"
        "server.port                 8800       horkos.yaml:14:3\n"
        "server.socket               null       default\n"
        "server.tls.cert             null       default\n"
        "server.tls.key              null       default\n"
        "server.trust_socket_proxy   false      default\n"
        "server.max_request_bytes    1048576    default\n"
        "server.shutdown_timeout     10.0       default\n"
        "server.session_idle_hours   12         default\n"
    )
    assert "agents[0].id   reviewer  horkos.yaml:11:5" in explain("agents[].id")[1]
    assert "agents[0].role" in explain("agents[0]")[1]


def test_defaults_need_no_file() -> None:
    code, out, _ = explain("--defaults", "agents[3].role")
    assert code == 0
    assert "Required      yes\n" in out
    assert "Value" not in out
    listing = explain("--defaults")[1].splitlines()
    assert "server.port                    8787" in listing
    assert "project.name                   required" in listing
    assert "agents[].name                  optional" in listing
    assert "models.presets.<name>.model    required" in listing


def test_an_unknown_key_is_a_usage_error_with_the_closest_key() -> None:
    code, out, err = explain("server.prot")
    assert (code, out) == (2, "")
    assert err == (
        "error: horkos.yaml has no key server.prot.\n"
        "fix: did you mean server.port? Run horkos config explain --defaults to list every key.\n"
        + "code: config.no-such-key\n"
    )
    assert "did you mean" not in explain("zzz")[2]


def test_an_item_the_file_does_not_have(tmp_path: Path) -> None:
    write(tmp_path, CONFIG)
    code, _, err = explain("agents[4].id")
    assert code == 2
    assert err.startswith("error: horkos.yaml has no agents[4].id.\n")


def test_a_config_that_does_not_load_prints_its_problems(tmp_path: Path) -> None:
    write(tmp_path, CONFIG.replace("8800", "-1"))
    code, out, err = explain("server.port")
    assert code == 3
    assert out == "✗ horkos.yaml:14:9   server.port\n    Must be at least 0, got -1.\n"
    assert err.startswith("error: 1 problem in horkos.yaml.\n")


def test_json_for_one_key(tmp_path: Path) -> None:
    write(tmp_path, CONFIG)
    document = json.loads(explain("--json", "server.port")[1])
    assert document == {
        "ok": True,
        "key": "server.port",
        "description": "The port the server listens on, from 1 to 65535, or 0 to pick a free one.",
        "type": "whole number",
        "limits": ["0 to 65535"],
        "allowed": [],
        "rules": [],
        "required": False,
        "default": 8787,
        "only_when": None,
        "environment": "HORKOS_SERVER__PORT",
        "value": 8800,
        "source": {"kind": "file", "path": "horkos.yaml", "line": 14, "column": 3, "name": ""},
    }


def test_json_for_every_key_and_for_a_section(tmp_path: Path) -> None:
    write(tmp_path, CONFIG)
    document = json.loads(explain("--json")[1])
    assert document["file"] == "horkos.yaml"
    assert document["keys"][0]["key"] == "version"
    assert len(document["keys"]) == 55
    section = json.loads(explain("--json", "server")[1])
    assert [each["key"] for each in section["keys"]] == [
        "server.host",
        "server.port",
        "server.socket",
        "server.tls.cert",
        "server.tls.key",
        "server.trust_socket_proxy",
        "server.max_request_bytes",
        "server.shutdown_timeout",
        "server.session_idle_hours",
    ]
    defaults = json.loads(explain("--json", "--defaults")[1])
    assert len(defaults["keys"]) == 63
