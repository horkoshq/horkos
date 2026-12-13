"""horkos roles check and horkos roles show: output, --json, exit codes and the home screen."""

import json
from pathlib import Path

from typer.testing import CliRunner

from horkos.cli import app
from horkos.output.commands import home_commands
from tests.templates.rooms import library_role, posix, project

runner = CliRunner()
TEAM = [("coordinator", "coordinator"), ("api", "builder"), ("reviewer", "reviewer")]
ROLES = {name: library_role(name) for name in ("coordinator", "builder", "reviewer")}


def roles(*args: str) -> tuple[int, str, str]:
    result = runner.invoke(app, ["roles", *args])
    return result.exit_code, result.stdout, result.stderr


def test_check_lists_each_role_file_and_its_agents(tmp_path: Path) -> None:
    project(tmp_path, [*TEAM, ("api-2", "builder")], ROLES, coordinator="coordinator")
    code, out, _ = roles("check")
    assert code == 0
    assert out.splitlines() == [
        "✓ roles/coordinator.md   coordinator",
        "✓ roles/builder.md       api, api-2",
        "✓ roles/reviewer.md      reviewer",
        "",
        "3 role files in horkos.yaml are valid.",
    ]


def test_check_one_role_file(tmp_path: Path) -> None:
    project(tmp_path, [("reviewer", "reviewer")], ROLES)
    code, out, _ = roles("check")
    assert code == 0
    assert out.splitlines()[-1] == "1 role file in horkos.yaml is valid."


def test_check_json(tmp_path: Path) -> None:
    project(tmp_path, TEAM, ROLES, coordinator="coordinator")
    code, out, _ = roles("check", "--json")
    assert code == 0
    assert json.loads(out) == {
        "ok": True,
        "file": "horkos.yaml",
        "roles": [
            {"role": "roles/coordinator.md", "agents": ["coordinator"]},
            {"role": "roles/builder.md", "agents": ["api"]},
            {"role": "roles/reviewer.md", "agents": ["reviewer"]},
        ],
        "problems": [],
    }


def test_check_prints_each_problem_and_exits_3(tmp_path: Path) -> None:
    broken = ROLES | {"builder": ROLES["builder"].replace("## You never\n\n", "")}
    project(tmp_path, TEAM, broken, coordinator="coordinator")
    code, out, err = roles("check")
    assert code == 3
    assert posix(out).splitlines()[0].startswith("✗ roles/builder.md:")
    assert "The role has no You never section." in out
    assert posix(err).splitlines() == [
        "error: 1 problem in roles/builder.md.",
        "fix: correct each problem, then run horkos roles check again.",
    ]
    code, out, _ = roles("check", "--json")
    assert code == 3
    (problem,) = json.loads(out)["problems"]
    assert problem["code"] == "missing_section"


def test_check_an_unreadable_config(tmp_path: Path) -> None:
    code, _, err = roles("check")
    assert code == 3
    assert "error: The config couldn't be loaded." in err


def test_show_prints_the_role_filled_in(tmp_path: Path) -> None:
    project(tmp_path, TEAM, ROLES, coordinator="coordinator")
    code, out, _ = roles("show", "reviewer")
    assert code == 0
    assert out.startswith("## Mission\n\nYou review every change to Acme Notes before")
    assert "- api (api): Builds one unit at a time" in out
    assert "{{" not in out
    assert out.endswith(".\n")


def test_show_adds_a_final_line_break(tmp_path: Path) -> None:
    project(tmp_path, [("api", "builder")], {"builder": ROLES["builder"].rstrip("\n")})
    code, out, _ = roles("show", "api")
    assert code == 0
    assert out.endswith("so the record stays with the commit.\n")


def test_show_json(tmp_path: Path) -> None:
    project(tmp_path, TEAM, ROLES, coordinator="coordinator")
    code, out, _ = roles("show", "api", "--json")
    assert code == 0
    document = json.loads(out)
    assert document["agent"] == "api"
    assert document["role"] == "roles/builder.md"
    assert document["file"] == str(Path("roles/builder.md"))
    assert document["front_matter"] == {
        "title": "Builder",
        "summary": "Builds one unit at a time across the whole codebase, as a small diff with "
        "its tests, and reports exactly what changed.",
        "suggested_preset": "balanced",
        "reviews": False,
    }
    assert document["variables"]["coordinator"] == "coordinator (coordinator)"
    assert document["body"].startswith("## Mission\n")


def test_show_an_unknown_agent_exits_2(tmp_path: Path) -> None:
    project(tmp_path, TEAM, ROLES, coordinator="coordinator")
    code, _, err = roles("show", "web")
    assert code == 2
    assert err.splitlines() == [
        "error: horkos.yaml has no agent web.",
        "fix: name one of its agents: coordinator, api, reviewer.",
        "code: config.no-such-agent",
    ]


def test_show_a_broken_role_exits_3(tmp_path: Path) -> None:
    broken = ROLES | {"builder": ROLES["builder"].replace("{{ team }}", "{{ teams }}")}
    project(tmp_path, TEAM, broken, coordinator="coordinator")
    code, out, err = roles("show", "api")
    assert code == 3
    assert "teams isn't a variable." in out
    fix = "fix: correct each problem, then run horkos roles show api again."
    assert err.splitlines()[-1] == fix


def test_both_commands_are_on_the_home_screen() -> None:
    entries = {each.usage: each for each in home_commands()}
    assert entries["horkos roles check"].description == "Check the role files"
    assert entries["horkos roles show <agent>"].description == "Show an agent's role, filled in"
    assert entries["horkos roles check"].group == "Get started"
