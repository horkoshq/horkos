"""horkos config models: one line per agent, the default and the engine, --json and problems."""

import json
from pathlib import Path

from typer.testing import CliRunner

from horkos.cli import app
from horkos.config import using_table
from horkos.output.commands import home_commands
from tests.config.loader.files import MINIMAL, write
from tests.config.model_choice.tables import SECOND

runner = CliRunner()
AGENTS = "agents:\n  - id: reviewer\n    role: roles/reviewer.md\n"
SAMPLE = MINIMAL.removesuffix(AGENTS) + (
    "models:\n"
    "  default: { preset: balanced }\n"
    "  presets:\n"
    "    careful: { model: opus, effort: xhigh }\n"
    "  roles:\n"
    "    reviewer: { preset: careful }\n"
    "  extra_models:\n"
    "    - { name: claude-new-1, efforts: [low, medium, high] }\n"
    "agents:\n"
    "  - id: api\n"
    "    role: roles/reviewer.md\n"
    "    effort: high\n"
    "  - id: release\n"
    "    role: roles/release.md\n"
    "    preset: fast\n"
    "  - id: scout\n"
    "    role: roles/scout.md\n"
    "    model: claude-new-1\n"
    "  - id: plain\n"
    "    role: roles/scout.md\n"
    "    model: sonnet\n"
)
ROLES = ("reviewer", "release", "scout")


def models(*args: str, env: dict[str, str] | None = None) -> tuple[int, str, str]:
    result = runner.invoke(app, ["config", "models", *args], env=env)
    return result.exit_code, result.stdout, result.stderr


def test_one_line_per_agent_then_the_default_and_the_engine(tmp_path: Path) -> None:
    write(tmp_path, SAMPLE, roles=ROLES)
    code, out, _ = models()
    assert code == 0
    assert out.splitlines() == [
        "api       opus          high    model from the reviewer role's preset careful "
        "(horkos.yaml:14:17), effort from the agent (horkos.yaml:20:5)",
        "release   haiku         low     model and effort from the agent's preset fast "
        "(horkos.yaml:23:5)",
        "scout     claude-new-1  medium  model from the agent (horkos.yaml:26:5), effort from "
        "the default's preset balanced (horkos.yaml:10:14)",
        "plain     sonnet        medium  model from the agent (horkos.yaml:29:5), effort from "
        "the default's preset balanced (horkos.yaml:10:14)",
        "",
        "Default: preset balanced. Engine: claude-code.",
    ]


def test_a_default_left_out_has_no_place(tmp_path: Path) -> None:
    write(tmp_path, MINIMAL)
    out = models()[1]
    assert out.splitlines()[0] == (
        "reviewer   sonnet  medium  model and effort from the default's preset balanced"
    )


def test_a_value_from_the_environment_names_its_variable(tmp_path: Path) -> None:
    write(tmp_path, MINIMAL)
    out = models(env={"HORKOS_MODELS__DEFAULT__MODEL": "opus"})[1]
    assert "model from the default (HORKOS_MODELS__DEFAULT__MODEL)" in out
    assert out.endswith("Default: model opus. Engine: claude-code.\n")


def test_no_effort_set_is_left_to_the_engine(tmp_path: Path) -> None:
    write(tmp_path, MINIMAL + "models:\n  default: {model: opus}\n")
    assert models()[1].splitlines()[0] == (
        "reviewer   opus  engine default  model from the default (horkos.yaml:13:13), "
        "effort left to the engine"
    )


def test_an_engine_with_no_effort_levels_says_so_once(tmp_path: Path) -> None:
    text = MINIMAL + "engine:\n  kind: managed-agents\nmodels:\n  default: {preset: deep}\n"
    write(tmp_path, text)
    with using_table(SECOND):
        code, out, _ = models()
        document = json.loads(models("--json")[1])
    assert code == 0
    assert out.splitlines() == [
        "reviewer   wide-2  model from the default's preset deep (horkos.yaml:15:13)",
        "",
        "Default: preset deep. Engine: managed-agents. Effort: none (this engine has no effort "
        "levels).",
    ]
    assert document["has_efforts"] is False
    assert document["agents"][0]["effort"] is None
    assert document["agents"][0]["effort_from"] is None


def test_json_gives_the_same_fields(tmp_path: Path) -> None:
    write(tmp_path, SAMPLE, roles=ROLES)
    document = json.loads(models("--json")[1])
    assert {key: document[key] for key in ("ok", "file", "engine", "has_efforts")} == {
        "ok": True,
        "file": "horkos.yaml",
        "engine": "claude-code",
        "has_efforts": True,
    }
    assert document["default"] == {"preset": "balanced", "model": None, "effort": None}
    api = document["agents"][0]
    assert (api["id"], api["model"], api["effort"]) == ("api", "opus", "high")
    assert api["model_from"] == {
        "layer": "role",
        "role": "reviewer",
        "preset": "careful",
        "key": "models.roles.reviewer.preset",
        "source": {"kind": "file", "path": "horkos.yaml", "line": 14, "column": 17, "name": ""},
    }
    assert api["effort_from"]["key"] == "agents[0].effort"


def test_problems_print_as_validate_prints_them(tmp_path: Path) -> None:
    write(tmp_path, MINIMAL + "models:\n  default: {preset: turbo}\n")
    code, out, err = models()
    assert code == 3
    assert out.splitlines()[0] == "✗ horkos.yaml:13:21   models.default.preset"
    assert "There's no preset turbo." in out
    assert err.startswith("error: 1 problem in horkos.yaml.\n")


def test_it_is_listed_with_the_other_config_commands() -> None:
    entry = next(each for each in home_commands() if each.usage.startswith("horkos config models"))
    assert entry.description == "Show each agent's model and effort, and where they came from"
