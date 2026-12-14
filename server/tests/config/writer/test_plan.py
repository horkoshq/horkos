"""plan_change makes a change in memory, checks the whole result as load_config does, and says
what it does to each file. It never writes."""

import hashlib
import os
import sys
from pathlib import Path

import pytest

from horkos.config import (
    ConfigLoadError,
    DeleteKey,
    Edit,
    KeyPath,
    MoveKey,
    RenameKey,
    SetValue,
    WriteRoleFile,
    plan_change,
)
from tests.config.writer.files import CONFIG, ROLE, replaced, write_config

NEW_AGENT = {"id": "api", "name": "API", "role": "roles/team/api.md"}


def key(text: str) -> KeyPath:
    return KeyPath.parse(text)


def sha256(text: str) -> str:
    return f"sha256:{hashlib.sha256(text.encode('utf-8')).hexdigest()}"


def test_an_ok_plan_changes_only_the_value_and_keeps_every_comment(tmp_path: Path) -> None:
    file = write_config(tmp_path)
    plan = plan_change(file, (SetValue(key("server.port"), 8800),))
    assert (plan.ok, plan.unchanged, plan.problems) == (True, False, ())
    [config] = plan.files
    assert config.path == file.resolve()
    assert config.name == "horkos.yaml"
    assert (config.old_text, config.fingerprint) == (CONFIG, sha256(CONFIG))
    # Byte for byte: the comments above, after and below the key and the blank lines stay.
    assert config.new_text == replaced("port: 8787  # The default.", "port: 8800  # The default.")
    assert plan.diff == config.diff
    assert "-  port: 8787  # The default.\n+  port: 8800  # The default." in config.diff
    assert file.read_text(encoding="utf-8") == CONFIG


def test_a_plan_with_problems_keeps_the_loaders_problems(tmp_path: Path) -> None:
    file = write_config(tmp_path)
    plan = plan_change(file, (SetValue(key("server.port"), 80000),))
    assert not plan.ok
    assert [str(problem) for problem in plan.problems] == [
        "horkos.yaml:21:9: server.port: Must be at most 65535, got 80000."
    ]
    assert "+  port: 80000  # The default." in plan.diff


def test_the_result_is_checked_without_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HORKOS_SERVER__PORT", "8800")  # Would hide the bad value from load_config.
    file = write_config(tmp_path)
    plan = plan_change(file, (SetValue(key("server.port"), "eighty"),))
    assert [problem.key for problem in plan.problems] == [key("server.port")]


@pytest.mark.parametrize(
    "edits",
    [
        (SetValue(key("server.port"), 8787),),
        (DeleteKey(key("engine.model")),),
        (DeleteKey(key("agents[3]")),),
        (WriteRoleFile("roles/reviewer.md", ROLE),),
        (),
    ],
    ids=[
        "the same value",
        "a key not in the file",
        "an item not in the list",
        "the same text",
        "no edits",
    ],
)
def test_a_plan_that_changes_nothing_is_unchanged(tmp_path: Path, edits: tuple[Edit, ...]) -> None:
    file = write_config(tmp_path)
    plan = plan_change(file, edits)
    assert (plan.ok, plan.unchanged, plan.diff) == (True, True, "")
    assert plan.files[0].new_text == CONFIG


def test_a_mapping_set_again_is_a_change(tmp_path: Path) -> None:
    file = write_config(tmp_path)
    plan = plan_change(file, (SetValue(key("project"), {"name": "Acme"}),))
    assert (plan.ok, plan.unchanged) == (True, False)
    assert "-  name: Acme  # Shown in the header.\n+  name: Acme" in plan.diff


def test_delete_removes_the_sections_it_leaves_empty(tmp_path: Path) -> None:
    text = replaced("agents:\n", "models:\n  roles:\n    reviewer:\n      effort: high\nagents:\n")
    file = write_config(tmp_path, text)
    plan = plan_change(file, (DeleteKey(key("models.roles.reviewer.effort")),))
    assert plan.ok, plan.problems
    assert plan.files[0].new_text == CONFIG


def test_delete_never_removes_a_list_item_it_leaves_empty(tmp_path: Path) -> None:
    text = replaced("    role: roles/reviewer.md\n", "    role: roles/reviewer.md\n  - {name: x}\n")
    file = write_config(tmp_path, text)
    plan = plan_change(file, (DeleteKey(key("agents[1].name")),))
    assert "  - {}\n" in plan.files[0].new_text
    assert {problem.key for problem in plan.problems} >= {key("agents[1].id")}


def test_a_value_of_another_kind_is_a_change(tmp_path: Path) -> None:
    file = write_config(tmp_path)
    plan = plan_change(file, (SetValue(key("server.port"), "8787"),))
    assert not plan.unchanged
    assert [problem.key for problem in plan.problems] == [key("server.port")]


def test_a_new_agent_and_its_new_role_file_pass_together(tmp_path: Path) -> None:
    file = write_config(tmp_path)
    role = WriteRoleFile("roles/team/api.md", "You build the API.\r\n")
    plan = plan_change(file, (SetValue(key("agents[1]"), NEW_AGENT), role))
    assert plan.ok, plan.problems
    config, new_file = plan.files
    assert config.new_text == replaced(
        "    role: roles/reviewer.md\n",
        "    role: roles/reviewer.md\n  - id: api\n    name: API\n    role: roles/team/api.md\n",
    )
    assert new_file.path == (tmp_path / "roles" / "team" / "api.md").resolve()
    assert (new_file.name, new_file.old_text, new_file.fingerprint) == (
        "roles/team/api.md",
        None,
        "absent",
    )
    assert new_file.new_text == "You build the API.\r\n"
    assert new_file.diff.splitlines()[-1] == "+You build the API."
    assert plan.diff == f"{config.diff}\n{new_file.diff}"
    assert not (tmp_path / "roles" / "team").exists()


def test_a_new_agent_without_its_role_file_is_a_problem(tmp_path: Path) -> None:
    file = write_config(tmp_path)
    plan = plan_change(file, (SetValue(key("agents[1]"), NEW_AGENT),))
    assert [problem.code for problem in plan.problems] == ["role_file_missing"]


def test_the_last_text_for_a_role_file_wins(tmp_path: Path) -> None:
    file = write_config(tmp_path)
    edits = (
        WriteRoleFile("roles/reviewer.md", "First.\n"),
        WriteRoleFile("roles/reviewer.md", "Second.\n"),
    )
    plan = plan_change(file, edits)
    assert [change.new_text for change in plan.files[1:]] == ["Second.\n"]
    assert plan.files[1].fingerprint == sha256(ROLE)


def test_set_adds_the_missing_mappings_above_its_key(tmp_path: Path) -> None:
    file = write_config(tmp_path)
    plan = plan_change(file, (SetValue(key("models.roles.reviewer.effort"), "high"),))
    assert plan.ok, plan.problems
    assert plan.files[0].new_text == replaced(
        "    role: roles/reviewer.md\n",
        "    role: roles/reviewer.md\nmodels:\n  roles:\n    reviewer:\n      effort: high\n",
    )


@pytest.mark.parametrize(
    ("path", "message"),
    [
        (
            "agents[5].role",
            "Can't set agents[5].role: agents has 1 item, so there's no agents[5]. Add a new item "
            "whole, as one mapping set at agents[1].",
        ),
        (
            "agents[1].role",
            "Can't set agents[1].role: agents has 1 item, so there's no agents[1]. Add a new item "
            "whole, as one mapping set at agents[1].",
        ),
        (
            "agents[3]",
            "Can't set agents[3]: agents has 1 item, so there's no agents[3]. Add a new item "
            "whole, as one mapping set at agents[1].",
        ),
        (
            "models.extra_models[0].name",
            "Can't set models.extra_models[0].name: models.extra_models isn't in the file, so it "
            "has no item 0. Set models.extra_models to a whole list instead.",
        ),
        (
            "server.port.number",
            "Can't set server.port.number: horkos.yaml has no server.port.number.",
        ),
    ],
)
def test_set_never_makes_a_list_item_or_a_mapping_in_a_value(
    tmp_path: Path, path: str, message: str
) -> None:
    file = write_config(tmp_path)
    plan = plan_change(file, (SetValue(key(path), "x"),))
    [problem] = plan.problems
    assert (problem.key, problem.message, problem.code) == (key(path), message, "edit_failed")
    assert plan.unchanged


def test_an_edit_that_fails_stops_the_edits_after_it(tmp_path: Path) -> None:
    file = write_config(tmp_path)
    edits = (
        SetValue(key("server.port"), 8800),
        RenameKey(key("server.port"), "host"),
        DeleteKey(key("project")),
    )
    plan = plan_change(file, edits)
    assert [problem.message for problem in plan.problems] == [
        "Can't rename server.port: horkos.yaml already has server.host."
    ]
    assert "project:" in plan.files[0].new_text


def test_a_move_is_checked_like_any_edit(tmp_path: Path) -> None:
    file = write_config(tmp_path)
    plan = plan_change(file, (MoveKey(key("server.host"), KeyPath(), 0),))
    # Its lead, the comment line above it, goes with it.
    assert plan.files[0].new_text.startswith("# Who can reach it.\nhost: 127.0.0.1\n# yaml-")
    assert [problem.key for problem in plan.problems] == [key("host")]


@pytest.mark.parametrize("newline", ["\r\n", "\n"])
def test_line_endings_and_a_byte_order_mark_are_kept(tmp_path: Path, newline: str) -> None:
    file = write_config(tmp_path, "﻿" + CONFIG, newline)
    plan = plan_change(file, (SetValue(key("server.port"), 8800),))
    expected = "﻿" + replaced("port: 8787 ", "port: 8800 ")
    assert plan.files[0].new_text == expected.replace("\n", newline)
    assert plan.files[0].fingerprint == sha256(("﻿" + CONFIG).replace("\n", newline))


def test_a_file_that_cant_be_parsed_is_refused_as_load_config_would(tmp_path: Path) -> None:
    file = write_config(tmp_path, "version: 1\nversion: 1\n")
    with pytest.raises(ConfigLoadError) as caught:
        plan_change(file, (SetValue(key("server.port"), 8800),))
    assert [problem.code for problem in caught.value.problems] == ["yaml_duplicate_key"]


def test_a_role_file_that_is_a_folder_or_not_utf8_is_a_problem(tmp_path: Path) -> None:
    file = write_config(tmp_path)
    (tmp_path / "roles" / "team.md").mkdir()
    (tmp_path / "roles" / "latin.md").write_bytes(b"caf\xe9\n")
    plan = plan_change(
        file, (WriteRoleFile("roles/team.md", "x\n"), WriteRoleFile("roles/latin.md", "x\n"))
    )
    assert [(problem.code, problem.message) for problem in plan.problems] == [
        ("role_file_not_file", "roles/team.md is a folder, not a file."),
        (
            "role_file_not_utf8",
            "roles/latin.md isn't UTF-8 text, so it can't be put back if writing fails.",
        ),
    ]
    assert len(plan.files) == 1


def can_take_away_read_access() -> bool:
    """Whether a file's mode can stop this user reading it: not on Windows, and not as root."""
    if sys.platform == "win32":
        return False
    return os.geteuid() != 0


@pytest.mark.skipif(not can_take_away_read_access(), reason="Windows or root reads it anyway")
def test_a_role_file_that_cant_be_read_is_a_problem(tmp_path: Path) -> None:
    file = write_config(tmp_path)
    (tmp_path / "roles" / "reviewer.md").chmod(0)
    try:
        plan = plan_change(file, (WriteRoleFile("roles/reviewer.md", "x\n"),))
    finally:
        (tmp_path / "roles" / "reviewer.md").chmod(0o644)
    assert [problem.code for problem in plan.problems] == ["role_file_unreadable"]


def test_a_role_file_behind_a_link_out_of_the_folder_is_a_problem(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    project = tmp_path / "project"
    project.mkdir()
    file = write_config(project)
    try:
        (project / "shared").symlink_to(outside, target_is_directory=True)
    except OSError as error:  # Windows without Developer Mode or admin rights.
        pytest.skip(f"can't make a symlink here: {error}")
    plan = plan_change(file, (WriteRoleFile("shared/lead.md", "x\n"),))
    [problem] = plan.problems
    assert problem.code == "role_file_outside"
    assert problem.message == (
        f"shared/lead.md is behind a link to {(outside / 'lead.md').resolve()}, outside the "
        "folder of horkos.yaml."
    )


def test_a_link_inside_the_folder_writes_the_file_it_points_at(tmp_path: Path) -> None:
    file = write_config(tmp_path)
    linked = tmp_path / "roles" / "linked.md"
    try:
        linked.symlink_to(tmp_path / "roles" / "reviewer.md")
    except OSError as error:
        pytest.skip(f"can't make a symlink here: {error}")
    plan = plan_change(file, (WriteRoleFile("roles/linked.md", "x\n"),))
    assert plan.files[1].path == (tmp_path / "roles" / "reviewer.md").resolve()
    assert plan.files[1].old_text == ROLE
