"""render_role(): each variable's value, the code rule, and every way rendering can fail."""

import sys
from pathlib import Path

import pytest

from horkos.config import ConfigLoadError
from horkos.templates import VARIABLES, check_roles, render_role
from tests.templates.rooms import posix, project

FRONT = "---\ntitle: {title}\nsummary: {summary}\nsuggested_preset: fast\nreviews: false\n---\n"
EVERY = (
    "P={{ project.name }} O={{ operator.name }} H={{ operator.handle }} I={{ agent.id }} "
    "N={{ agent.name }} M={{ agent.model }} E={{ agent.effort }}\n"
    "C={{ coordinator }}\n`{{ kept }}` \\{{ literal }}\n{{ team }}\n"
)


def role(body: str, title: str = "Builder", summary: str = "Builds things.") -> str:
    return FRONT.format(title=title, summary=summary) + body


TEAM = {
    "builder": role(EVERY),
    "planner": role("Plans.\n", "Coordinator", "Plans the work."),
    "checker": role("Checks.\n", "Reviewer", "Reviews every unit."),
}


def test_every_variable_is_documented() -> None:
    assert list(VARIABLES) == [
        "project.name",
        "operator.name",
        "operator.handle",
        "agent.id",
        "agent.name",
        "agent.model",
        "agent.effort",
        "coordinator",
        "team",
    ]
    assert all(variable.about for variable in VARIABLES.values())


def test_every_variable_rendered(tmp_path: Path) -> None:
    agents = [("coordinator", "planner"), ("api", "builder"), ("reviewer", "checker")]
    loaded = project(tmp_path, agents, TEAM, coordinator="coordinator")
    rendered = render_role(loaded, "api")
    assert rendered.body == (
        "P=Acme Notes O=Dana Ortiz H=dana I=api N=api M=sonnet E=medium\n"
        "C=coordinator (coordinator)\n`{{ kept }}` {{ literal }}\n"
        "- coordinator (coordinator): Plans the work.\n"
        "- reviewer (reviewer): Reviews every unit.\n"
    )
    assert list(rendered.variables) == [
        "project.name",
        "operator.name",
        "operator.handle",
        "agent.id",
        "agent.name",
        "agent.model",
        "agent.effort",
        "coordinator",
        "team",
    ]
    assert rendered.variables["agent.model"] == "sonnet"
    assert (rendered.agent, rendered.role) == ("api", "roles/builder.md")
    assert rendered.file == Path("roles/builder.md")
    assert rendered.front_matter.title == "Builder"


def test_no_coordinator_and_no_teammates(tmp_path: Path) -> None:
    loaded = project(tmp_path, [("api", "builder")], TEAM)
    body = render_role(loaded, "api").body
    assert "C=Dana Ortiz (dana), the operator, as no agent coordinates this room\n" in body
    assert body.endswith("You are the only agent in this room.\n")


def test_effort_left_to_the_engine(tmp_path: Path) -> None:
    extra = "models:\n  default: { model: sonnet }\n"
    loaded = project(tmp_path, [("api", "builder")], TEAM, extra=extra)
    assert "E=the engine's default\n" in render_role(loaded, "api").body


def test_a_variable_used_twice_is_filled_twice(tmp_path: Path) -> None:
    roles = {"builder": role("{{ agent.id }} and {{agent.id}}\n")}
    rendered = render_role(project(tmp_path, [("api", "builder")], roles), "api")
    assert rendered.body == "api and api\n"
    assert dict(rendered.variables) == {"agent.id": "api"}


def test_an_unknown_agent(tmp_path: Path) -> None:
    loaded = project(tmp_path, [("api", "builder")], TEAM)
    with pytest.raises(KeyError):
        render_role(loaded, "web")


def test_problems_name_files_from_cwd(tmp_path: Path) -> None:
    roles = {"builder": role("{{ nope }}\n")}
    loaded = project(tmp_path, [("api", "builder")], roles)
    with pytest.raises(ConfigLoadError) as caught:
        render_role(loaded, "api", cwd=tmp_path / "roles")
    assert [str(each) for each in caught.value.problems] == [
        "builder.md:7:1: nope isn't a variable. Use one of project.name, operator.name, "
        "operator.handle, agent.id, agent.name, agent.model, agent.effort, coordinator, team, "
        "or write \\{{ for a literal {{."
    ]
    with pytest.raises(ConfigLoadError) as outside:
        render_role(loaded, "api", cwd=tmp_path / "elsewhere")
    assert str(outside.value).startswith(str(tmp_path / "roles" / "builder.md"))


def test_a_broken_front_matter_stops_rendering(tmp_path: Path) -> None:
    loaded = project(tmp_path, [("api", "builder")], {"builder": "No front matter.\n"})
    with pytest.raises(ConfigLoadError) as caught:
        render_role(loaded, "api")
    assert caught.value.problems[0].code == "no_front_matter"


def test_a_teammate_s_broken_front_matter_stops_the_team(tmp_path: Path) -> None:
    roles = {"builder": role("{{ team }}\n"), "checker": "No front matter.\n"}
    loaded = project(tmp_path, [("api", "builder"), ("reviewer", "checker")], roles)
    with pytest.raises(ConfigLoadError) as caught:
        render_role(loaded, "api")
    assert posix(str(caught.value.problems[0].source)) == "roles/checker.md:1:1"


def test_a_role_file_removed_after_loading(tmp_path: Path) -> None:
    loaded = project(tmp_path, [("api", "builder")], TEAM)
    (tmp_path / "roles" / "builder.md").unlink()
    with pytest.raises(ConfigLoadError) as caught:
        render_role(loaded, "api")
    (problem,) = caught.value.problems
    assert problem.code == "role_file_unusable"
    assert problem.fix == "Run horkos config validate, which says what's wrong with it."


def test_a_role_file_too_large(tmp_path: Path) -> None:
    loaded = project(tmp_path, [("api", "builder")], TEAM)
    (tmp_path / "roles" / "builder.md").write_bytes(b"x" * (256 * 1024 + 1))
    with pytest.raises(ConfigLoadError) as caught:
        render_role(loaded, "api")
    assert posix(str(caught.value)) == (
        "roles/builder.md:1:1: roles/builder.md is larger than 256 KiB. Make it shorter."
    )


def test_a_role_file_that_is_not_utf8(tmp_path: Path) -> None:
    loaded = project(tmp_path, [("api", "builder")], TEAM)
    (tmp_path / "roles" / "builder.md").write_bytes(b"\xff\xfe")
    with pytest.raises(ConfigLoadError) as caught:
        render_role(loaded, "api")
    assert caught.value.problems[0].code == "not_utf8"


def test_a_byte_order_mark_and_crlf_are_read(tmp_path: Path) -> None:
    loaded = project(tmp_path, [("api", "builder")], TEAM)
    text = "﻿" + role("Line {{ agent.id }}\nnext\n").replace("\n", "\r\n")
    (tmp_path / "roles" / "builder.md").write_bytes(text.encode("utf-8"))
    assert render_role(loaded, "api").body == "Line api\nnext\n"


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_a_role_file_that_cannot_be_read(tmp_path: Path) -> None:
    loaded = project(tmp_path, [("api", "builder")], TEAM)
    file = tmp_path / "roles" / "builder.md"
    file.chmod(0)
    try:
        with pytest.raises(ConfigLoadError) as caught:
            render_role(loaded, "api")
    finally:
        file.chmod(0o644)
    assert caught.value.problems[0].code == "file_unreadable"


def test_check_roles_reports_a_file_it_cannot_read(tmp_path: Path) -> None:
    loaded = project(tmp_path, [("api", "builder")], TEAM)
    (tmp_path / "roles" / "builder.md").unlink()
    (problem,) = check_roles(loaded)
    assert problem.code == "role_file_unusable"
