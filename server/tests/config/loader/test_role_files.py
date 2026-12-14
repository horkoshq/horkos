import os
import sys
from pathlib import Path

import pytest

from horkos.config import ConfigLoadError, load_config
from tests.config.loader.files import MINIMAL, load, problems, write

ROLE_LINE = "horkos.yaml:12:11: agents[0].role"


def with_role(role: str) -> str:
    return MINIMAL.replace("roles/reviewer.md", role)


def link(target: Path, at: Path) -> None:
    """Make a symlink, or skip the test where this system or user can't make one."""
    try:
        at.symlink_to(target, target_is_directory=target.is_dir())
    except OSError as error:  # Windows without Developer Mode or admin rights.
        pytest.skip(f"can't make a symlink here: {error}")


def test_a_role_file_inside_the_folder_is_accepted(tmp_path: Path) -> None:
    (tmp_path / "roles" / "team").mkdir(parents=True)
    (tmp_path / "roles" / "team" / "lead.md").write_text("Lead.\n", encoding="utf-8")
    loaded = load(tmp_path, with_role("roles/team/lead.md"))
    assert loaded.config.agents[0].role == "roles/team/lead.md"


def test_a_missing_role_file_points_at_its_role_line(tmp_path: Path) -> None:
    assert problems(tmp_path, with_role("roles/builder.md")) == [
        f"{ROLE_LINE}: The role file roles/builder.md doesn't exist. It's read from {tmp_path}. "
        "Create it, or correct the path."
    ]


def test_every_missing_role_file_is_reported(tmp_path: Path) -> None:
    text = MINIMAL + "  - id: a\n    role: roles/a.md\n  - id: b\n    role: roles/b.md\n"
    assert [line.split(": ")[1] for line in problems(tmp_path, text)] == [
        "agents[1].role",
        "agents[2].role",
    ]


def test_a_folder_isnt_a_role_file(tmp_path: Path) -> None:
    (tmp_path / "roles" / "folder.md").mkdir(parents=True)
    assert problems(tmp_path, with_role("roles/folder.md")) == [
        f"{ROLE_LINE}: roles/folder.md is a folder, not a file. Point role at a Markdown file."
    ]


@pytest.mark.skipif(sys.platform == "win32", reason="named pipes need a POSIX system")
def test_a_role_file_must_be_a_regular_file(tmp_path: Path) -> None:
    (tmp_path / "roles").mkdir()
    if sys.platform != "win32":  # Type checkers read os for each system: Windows has no mkfifo.
        os.mkfifo(tmp_path / "roles" / "pipe.md")
    assert problems(tmp_path, with_role("roles/pipe.md")) == [
        f"{ROLE_LINE}: roles/pipe.md isn't a file. Point role at a Markdown file."
    ]


def test_a_link_inside_the_folder_is_accepted(tmp_path: Path) -> None:
    (tmp_path / "roles").mkdir()
    (tmp_path / "shared.md").write_text("Shared.\n", encoding="utf-8")
    link(tmp_path / "shared.md", tmp_path / "roles" / "linked.md")
    assert load(tmp_path, with_role("roles/linked.md")).config.agents[0].role == "roles/linked.md"


def test_a_link_out_of_the_folder_is_refused(tmp_path: Path) -> None:
    project, outside = tmp_path / "project", tmp_path / "outside.md"
    (project / "roles").mkdir(parents=True)
    outside.write_text("Elsewhere.\n", encoding="utf-8")
    link(outside, project / "roles" / "escape.md")
    assert problems(project, with_role("roles/escape.md")) == [
        f"{ROLE_LINE}: roles/escape.md is a link to {outside.resolve()}, outside the folder that "
        "holds horkos.yaml. Copy the file into that folder, or link inside it."
    ]


def test_a_linked_folder_out_of_the_folder_is_refused(tmp_path: Path) -> None:
    project, elsewhere = tmp_path / "project", tmp_path / "elsewhere"
    project.mkdir()
    elsewhere.mkdir()
    (elsewhere / "lead.md").write_text("Lead.\n", encoding="utf-8")
    link(elsewhere, project / "team")
    [found] = problems(project, with_role("team/lead.md"))
    assert found.startswith(f"{ROLE_LINE}: team/lead.md is a link to {elsewhere.resolve()}")


@pytest.mark.parametrize(
    ("role", "message"),
    [
        (
            "roles\\\\reviewer.md",
            "roles\\reviewer.md uses backslashes. Use forward slashes, such as roles/reviewer.md, "
            "so the config works on every system.",
        ),
        (
            "C:/roles/reviewer.md",
            "C:/roles/reviewer.md isn't relative. Write it from the folder that holds "
            "horkos.yaml, such as roles/reviewer.md.",
        ),
        (
            "'C:\\roles\\reviewer.md'",
            "C:\\roles\\reviewer.md uses backslashes. Use forward slashes, such as "
            "roles/reviewer.md, so the config works on every system.",
        ),
    ],
)
def test_a_windows_path_is_refused_once_and_not_looked_for(
    tmp_path: Path, role: str, message: str
) -> None:
    text = with_role(f'"{role}"' if not role.startswith("'") else role)
    assert problems(tmp_path, text) == [f"{ROLE_LINE}: {message}"]


@pytest.mark.skipif(sys.platform != "win32", reason="drive letters and \\ exist only on Windows")
def test_a_role_file_is_found_with_windows_separators(tmp_path: Path) -> None:
    (tmp_path / "Roles" / "Team").mkdir(parents=True)
    (tmp_path / "Roles" / "Team" / "Lead.md").write_text("Lead.\n", encoding="utf-8")
    # Windows paths ignore case, and the forward slashes become backslashes.
    assert load(tmp_path, with_role("roles/team/lead.md")).config.agents[0].role


def test_a_pending_role_file_counts_as_there(tmp_path: Path) -> None:
    write(tmp_path, with_role("roles/builder.md"))
    pending = tmp_path / "roles" / "builder.md"
    loaded = load_config(environ={}, cwd=tmp_path, files=[pending])
    assert loaded.config.agents[0].role == "roles/builder.md"
    assert not pending.exists()


def test_a_pending_role_file_is_checked_like_any_other(tmp_path: Path) -> None:
    write(tmp_path, with_role("roles/team/lead.md"))
    (tmp_path / "roles" / "team" / "lead.md").mkdir(parents=True)
    with pytest.raises(ConfigLoadError) as caught:
        load_config(environ={}, cwd=tmp_path, files=[tmp_path / "roles" / "team" / "lead.md"])
    assert [problem.code for problem in caught.value.problems] == ["role_file_not_file"]


def test_a_pending_role_file_behind_a_link_out_of_the_folder_is_refused(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    project = tmp_path / "project"
    project.mkdir()
    write(project, with_role("shared/lead.md"))
    link(outside, project / "shared")
    with pytest.raises(ConfigLoadError) as caught:
        load_config(environ={}, cwd=project, files=[project / "shared" / "lead.md"])
    assert [problem.code for problem in caught.value.problems] == ["role_file_outside"]
