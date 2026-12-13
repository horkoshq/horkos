"""apply_plan writes a checked plan's files, role files first, refuses a file changed since it
was read, and puts every file back when a write fails."""

import os
import stat
import sys
import threading
from collections.abc import Callable
from pathlib import Path

import pytest

from horkos.config import (
    Edit,
    KeyPath,
    Plan,
    SetValue,
    WriteError,
    WriteRoleFile,
    apply_plan,
    plan_change,
    replace_file,
)
from tests.config.writer.files import CONFIG, ROLE, replaced, write_config

PORT = SetValue(KeyPath.parse("server.port"), 8800)
NEW_AGENT = SetValue(KeyPath.parse("agents[1]"), {"id": "api", "role": "roles/team/api.md"})
NEW_ROLE = WriteRoleFile("roles/team/api.md", "You build the API.\n")
REVIEWER = WriteRoleFile("roles/reviewer.md", "You review every change, twice.\r\n")
EVERY_KIND = (PORT, NEW_AGENT, NEW_ROLE, REVIEWER)
"""A change to horkos.yaml, to a role file that's there and to a new one in a new folder."""


def plan(folder: Path, *edits: Edit) -> Plan:
    made = plan_change(folder / "horkos.yaml", edits)
    assert made.ok, made.problems
    return made


def as_before(folder: Path) -> None:
    """Every file is as write_config left it, and nothing else is there."""
    assert (folder / "horkos.yaml").read_bytes() == CONFIG.encode()
    assert (folder / "roles" / "reviewer.md").read_bytes() == ROLE.encode()
    assert sorted(each.name for each in (folder / "roles").iterdir()) == ["reviewer.md"]
    assert sorted(each.name for each in folder.iterdir()) == ["horkos.yaml", "roles"]


def test_an_ok_plan_is_written(tmp_path: Path) -> None:
    write_config(tmp_path)
    applied = apply_plan(plan(tmp_path, PORT))
    assert applied.edits == (PORT,)
    assert [change.name for change in applied.files] == ["horkos.yaml"]
    expected = replaced("port: 8787 ", "port: 8800 ")
    assert (tmp_path / "horkos.yaml").read_bytes() == expected.encode()


def test_role_files_are_written_before_horkos_yaml(tmp_path: Path) -> None:
    write_config(tmp_path)
    applied = apply_plan(plan(tmp_path, *EVERY_KIND))
    names = [change.name for change in applied.files]
    assert names == ["roles/team/api.md", "roles/reviewer.md", "horkos.yaml"]
    assert (tmp_path / "roles" / "team" / "api.md").read_bytes() == b"You build the API.\n"
    assert (tmp_path / "roles" / "reviewer.md").read_bytes() == REVIEWER.text.encode()
    assert "  - id: api\n" in (tmp_path / "horkos.yaml").read_text(encoding="utf-8")
    assert all(change.diff for change in applied.files)


def test_an_unchanged_plan_writes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_config(tmp_path)
    unchanged = plan(tmp_path, SetValue(KeyPath.parse("server.port"), 8787))
    monkeypatch.setattr("horkos.config.writer.apply.replace_file", None)  # Any call would fail.
    assert apply_plan(unchanged).files == ()


def test_a_plan_with_problems_is_refused(tmp_path: Path) -> None:
    write_config(tmp_path)
    broken = plan_change(tmp_path / "horkos.yaml", (SetValue(KeyPath.parse("server.port"), 70000),))
    with pytest.raises(WriteError) as caught:
        apply_plan(broken)
    assert caught.value.message == "The change to horkos.yaml has problems, so nothing was written."
    assert caught.value.fix == "Correct each problem, then make the change again."
    as_before(tmp_path)


def edit_config(folder: Path) -> None:
    (folder / "horkos.yaml").write_text("version: 1\n", encoding="utf-8")


def remove_config(folder: Path) -> None:
    (folder / "horkos.yaml").unlink()


def make_config_a_folder(folder: Path) -> None:
    (folder / "horkos.yaml").unlink()
    (folder / "horkos.yaml").mkdir()


def edit_role_file(folder: Path) -> None:
    (folder / "roles" / "reviewer.md").write_text("Hi.\n", encoding="utf-8")


def make_the_new_role_file(folder: Path) -> None:
    (folder / "roles" / "team").mkdir()
    (folder / "roles" / "team" / "api.md").write_text("Dana's.\n", encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "edit_meanwhile"),
    [
        ("horkos.yaml", edit_config),
        ("horkos.yaml", remove_config),
        ("horkos.yaml", make_config_a_folder),
        ("roles/reviewer.md", edit_role_file),
        ("roles/team/api.md", make_the_new_role_file),
    ],
    ids=[
        "horkos.yaml edited",
        "horkos.yaml removed",
        "horkos.yaml made a folder",
        "a role file edited",
        "a new role file made",
    ],
)
def test_a_file_changed_since_the_plan_read_it_is_refused(
    tmp_path: Path, name: str, edit_meanwhile: Callable[[Path], object]
) -> None:
    write_config(tmp_path)
    stale = plan(tmp_path, *EVERY_KIND)
    edit_meanwhile(tmp_path)
    after_edit = contents(tmp_path)
    with pytest.raises(WriteError) as caught:
        apply_plan(stale)
    assert caught.value.message == f"{name} changed since it was read."
    assert caught.value.fix == "Review the change again."
    assert contents(tmp_path) == after_edit  # Nothing was written over the edit, or elsewhere.


def contents(folder: Path) -> dict[Path, bytes]:
    return {path: path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def fail_write(monkeypatch: pytest.MonkeyPatch, number: int) -> list[str]:
    """Make the `number`th write fail, as a full disk would. Returns the files written to, in
    order, the put-back writes included."""
    calls: list[str] = []

    def write(path: Path, text: str, **options: object) -> Path | None:
        calls.append(path.name)
        if len(calls) == number:
            raise WriteError(
                f"{path.name} couldn't be written: No space left on device.", "Free some space."
            )
        return replace_file(path, text, **options)  # pyright: ignore[reportArgumentType]

    monkeypatch.setattr("horkos.config.writer.apply.replace_file", write)
    return calls


@pytest.mark.parametrize(
    "number", [1, 2, 3], ids=["the new role file", "the role file", "horkos.yaml"]
)
def test_when_a_write_fails_every_file_is_put_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, number: int
) -> None:
    write_config(tmp_path)
    change = plan(tmp_path, *EVERY_KIND)
    calls = fail_write(monkeypatch, number)
    failing = ["api.md", "reviewer.md", "horkos.yaml"][number - 1]
    with pytest.raises(WriteError) as caught:
        apply_plan(change)
    assert caught.value.message == (
        f"{failing} couldn't be written: No space left on device. Every file was put back as "
        "it was."
    )
    assert caught.value.fix == "Free some space."
    as_before(tmp_path)  # The new folder roles/team is gone too.
    # The writes, then the existing files put back, newest first; a new file is removed.
    assert (
        calls
        == {
            1: ["api.md"],
            2: ["api.md", "reviewer.md"],
            3: ["api.md", "reviewer.md", "horkos.yaml", "reviewer.md"],
        }[number]
    )


def test_a_failing_rename_is_put_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_config(tmp_path, newline="\r\n")
    change = plan(tmp_path, PORT, REVIEWER)
    real = os.replace

    def rename(source: str | os.PathLike[str], target: str | os.PathLike[str]) -> None:
        if Path(target).name == "horkos.yaml":
            raise PermissionError(13, "Access is denied")  # As Windows says when it's open.
        real(source, target)

    monkeypatch.setattr("os.replace", rename)
    with pytest.raises(WriteError) as caught:
        apply_plan(change)
    assert caught.value.message == (
        "horkos.yaml couldn't be written: Access is denied. It's unchanged. Every file was put "
        "back as it was."
    )
    assert (tmp_path / "horkos.yaml").read_bytes() == CONFIG.replace("\n", "\r\n").encode()
    assert (tmp_path / "roles" / "reviewer.md").read_bytes() == ROLE.encode()
    assert not list(tmp_path.rglob(".*.tmp"))


def test_a_read_only_role_file_stops_the_change_before_anything_is_written(tmp_path: Path) -> None:
    write_config(tmp_path)
    change = plan(tmp_path, PORT, REVIEWER)
    reviewer = tmp_path / "roles" / "reviewer.md"
    reviewer.chmod(stat.S_IREAD)
    try:
        with pytest.raises(WriteError) as caught:
            apply_plan(change)
    finally:
        reviewer.chmod(stat.S_IREAD | stat.S_IWRITE)
    assert caught.value.message == (
        "reviewer.md is read-only, so it wasn't changed. Every file was put back as it was."
    )
    as_before(tmp_path)


def test_a_folder_that_cant_be_made_stops_the_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_config(tmp_path)
    change = plan(tmp_path, PORT, NEW_AGENT, NEW_ROLE)

    def refuse(*_: object, **__: object) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr("pathlib.Path.mkdir", refuse)
    with pytest.raises(WriteError) as caught:
        apply_plan(change)
    assert caught.value.message == (
        "roles/team/api.md couldn't be written: Permission denied. Every file was put back as it "
        "was."
    )
    assert caught.value.fix == (
        f"Check that you can write to {(tmp_path / 'roles' / 'team').resolve()}, then try again."
    )
    as_before(tmp_path)


def test_files_that_cant_be_put_back_are_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_config(tmp_path)
    change = plan(tmp_path, *EVERY_KIND)
    fail_write(monkeypatch, 3)  # horkos.yaml fails; roles/reviewer.md is put back...

    def stuck(*_: object) -> None:
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr("pathlib.Path.unlink", stuck)  # ...but the new file can't be removed.
    with pytest.raises(WriteError) as caught:
        apply_plan(change)
    assert caught.value.message == (
        "horkos.yaml couldn't be written: No space left on device. roles/team/api.md couldn't "
        "be put back, and may hold the new text."
    )
    assert caught.value.fix == "Check roles/team/api.md. Free some space."
    assert (tmp_path / "horkos.yaml").read_bytes() == CONFIG.encode()
    assert (tmp_path / "roles" / "reviewer.md").read_bytes() == ROLE.encode()


def test_two_writers_in_one_process_take_turns(tmp_path: Path) -> None:
    write_config(tmp_path)
    first = plan(tmp_path, PORT)
    second = plan(tmp_path, SetValue(KeyPath.parse("server.port"), 9900))
    errors: list[WriteError] = []

    def apply(change: Plan) -> None:
        try:
            apply_plan(change)
        except WriteError as error:
            errors.append(error)

    threads = [threading.Thread(target=apply, args=(each,)) for each in (first, second)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert [error.message for error in errors] == ["horkos.yaml changed since it was read."]
    text = (tmp_path / "horkos.yaml").read_text(encoding="utf-8")
    assert ("port: 8800 " in text) != ("port: 9900 " in text)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no POSIX permission bits")
def test_a_new_role_file_gets_the_permissions_of_horkos_yaml(tmp_path: Path) -> None:
    write_config(tmp_path)
    (tmp_path / "horkos.yaml").chmod(0o640)
    apply_plan(plan(tmp_path, NEW_AGENT, NEW_ROLE))
    assert stat.S_IMODE((tmp_path / "roles" / "team" / "api.md").stat().st_mode) == 0o640
    assert stat.S_IMODE((tmp_path / "horkos.yaml").stat().st_mode) == 0o640
