"""replace_file writes atomically after a backup, keeps the file's bytes and permissions, and
leaves the original untouched when anything fails before the swap. preview shows the change."""

import os
import stat
import sys
from pathlib import Path

import pytest

from horkos.config import WriteError, backup_path, preview, replace_file

OLD = "version: 1\nname: Acme\n"
NEW = "version: 2\nname: Acme\n"
POSIX = pytest.mark.skipif(sys.platform == "win32", reason="Windows has no POSIX permission bits")


def config(tmp_path: Path, text: str = OLD) -> Path:
    file = tmp_path / "horkos.yaml"
    file.write_bytes(text.encode("utf-8"))
    return file


def files(tmp_path: Path) -> list[str]:
    return sorted(each.name for each in tmp_path.iterdir())


def test_it_writes_the_text_and_backs_up_the_original(tmp_path: Path) -> None:
    file = config(tmp_path)
    backup = replace_file(file, NEW, backup_version=1)
    assert backup is not None
    assert backup == tmp_path / "horkos.yaml.v1.bak"
    assert file.read_bytes() == NEW.encode()
    assert backup.read_bytes() == OLD.encode()
    assert files(tmp_path) == ["horkos.yaml", "horkos.yaml.v1.bak"]


def test_a_backup_is_never_overwritten(tmp_path: Path) -> None:
    file = config(tmp_path)
    assert replace_file(file, NEW, backup_version=1) == tmp_path / "horkos.yaml.v1.bak"
    assert replace_file(file, "third\n", backup_version=1) == tmp_path / "horkos.yaml.v1-2.bak"
    assert replace_file(file, "fourth\n", backup_version=1) == tmp_path / "horkos.yaml.v1-3.bak"
    assert (tmp_path / "horkos.yaml.v1.bak").read_text(encoding="utf-8") == OLD
    assert (tmp_path / "horkos.yaml.v1-2.bak").read_text(encoding="utf-8") == NEW
    assert backup_path(file, 1) == tmp_path / "horkos.yaml.v1-4.bak"


def test_without_a_backup_nothing_else_is_left(tmp_path: Path) -> None:
    file = config(tmp_path)
    assert replace_file(file, NEW) is None
    assert files(tmp_path) == ["horkos.yaml"]


def test_line_endings_and_a_byte_order_mark_are_written_as_given(tmp_path: Path) -> None:
    file = config(tmp_path)
    replace_file(file, "﻿version: 1\r\nname: Acme\r\n")
    assert file.read_bytes() == b"\xef\xbb\xbfversion: 1\r\nname: Acme\r\n"


@POSIX
def test_the_permissions_are_kept(tmp_path: Path) -> None:
    file = config(tmp_path)
    file.chmod(0o640)
    backup = replace_file(file, NEW, backup_version=1)
    assert stat.S_IMODE(file.stat().st_mode) == 0o640
    assert backup is not None
    assert stat.S_IMODE(backup.stat().st_mode) == 0o640


def test_a_read_only_file_is_a_clear_error(tmp_path: Path) -> None:
    file = config(tmp_path)
    file.chmod(stat.S_IREAD)
    try:
        with pytest.raises(WriteError) as caught:
            replace_file(file, NEW, backup_version=1)
        assert caught.value.message == "horkos.yaml is read-only, so it wasn't changed."
        assert caught.value.fix == "Make horkos.yaml writable, then run the command again."
        assert file.read_bytes() == OLD.encode()
        assert files(tmp_path) == ["horkos.yaml"]
    finally:
        file.chmod(stat.S_IREAD | stat.S_IWRITE)


def test_a_missing_file_is_a_clear_error(tmp_path: Path) -> None:
    with pytest.raises(WriteError, match=r"^horkos.yaml can't be read: "):
        replace_file(tmp_path / "horkos.yaml", NEW, backup_version=1)


@pytest.mark.parametrize(
    "failing",
    ["os.fsync", "os.chmod", "pathlib.Path.read_bytes", "os.replace"],
    ids=["writing the text", "setting its permissions", "making the backup", "the swap"],
)
def test_a_failure_before_the_swap_leaves_the_original_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failing: str
) -> None:
    file = config(tmp_path)

    def fail(*_: object, **__: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(failing, fail)
    with pytest.raises(WriteError) as caught:
        replace_file(file, NEW, backup_version=1)
    monkeypatch.undo()
    assert caught.value.message == (
        "horkos.yaml couldn't be written: No space left on device. It's unchanged."
    )
    assert (
        caught.value.fix == f"Check that you can write to {tmp_path}, then run the command again."
    )
    assert file.read_bytes() == OLD.encode()
    assert files(tmp_path) == ["horkos.yaml"]  # No temporary file and no backup left.


def test_the_temporary_file_is_beside_the_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    swapped: list[tuple[str, str]] = []
    real = os.replace

    def spy(source: str | os.PathLike[str], target: str | os.PathLike[str]) -> None:
        swapped.append((str(source), str(target)))
        real(source, target)

    monkeypatch.setattr("os.replace", spy)
    file = config(tmp_path)
    replace_file(file, NEW, backup_version=1)
    [(source, target)] = swapped
    assert Path(source).parent == tmp_path
    assert Path(source).name.startswith(".horkos.yaml.")
    assert target == str(file)


def test_preview_is_a_unified_diff_with_three_lines_of_context() -> None:
    old = "".join(f"line {n}\n" for n in range(1, 11))
    new = old.replace("line 5\n", "line five\n")
    assert preview(old, new, "horkos.yaml") == "\n".join(
        [
            "--- horkos.yaml (now)",
            "+++ horkos.yaml (after)",
            "@@ -2,7 +2,7 @@",
            " line 2",
            " line 3",
            " line 4",
            "-line 5",
            "+line five",
            " line 6",
            " line 7",
            " line 8",
        ]
    )


def test_preview_leaves_out_line_endings_and_a_byte_order_mark() -> None:
    assert preview("﻿a: 1\r\n", "a: 1\n", "horkos.yaml") == ""
    assert preview(OLD, OLD, "horkos.yaml") == ""


def test_a_backup_made_meanwhile_is_kept_and_the_next_number_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = config(tmp_path)
    taken = tmp_path / "horkos.yaml.v1.bak"
    names = iter([taken, tmp_path / "horkos.yaml.v1-2.bak"])
    taken.write_text("someone else's\n", encoding="utf-8")

    def taken_first(*_: object) -> Path:
        return next(names)

    monkeypatch.setattr("horkos.config.document.write.backup_path", taken_first)
    assert replace_file(file, NEW, backup_version=1) == tmp_path / "horkos.yaml.v1-2.bak"
    assert taken.read_text(encoding="utf-8") == "someone else's\n"


def test_a_backup_that_fails_halfway_is_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = config(tmp_path)
    real = os.chmod

    def chmod(target: str | os.PathLike[str], mode: int) -> None:
        if str(target).endswith(".bak"):
            raise OSError(1, "Operation not permitted")
        real(target, mode)

    monkeypatch.setattr("os.chmod", chmod)
    with pytest.raises(WriteError, match="Operation not permitted"):
        replace_file(file, NEW, backup_version=1)
    assert files(tmp_path) == ["horkos.yaml"]
    assert file.read_bytes() == OLD.encode()


def test_a_new_file_is_made_with_the_permissions_given(tmp_path: Path) -> None:
    file = tmp_path / "reviewer.md"
    assert replace_file(file, "You review.\r\n", new_file_mode=0o640, backup_version=1) is None
    assert file.read_bytes() == b"You review.\r\n"
    assert files(tmp_path) == ["reviewer.md"]  # No backup of a file that wasn't there.
    if sys.platform != "win32":
        assert stat.S_IMODE(file.stat().st_mode) == 0o640


@POSIX
def test_a_file_that_is_there_keeps_its_own_permissions(tmp_path: Path) -> None:
    file = config(tmp_path)
    file.chmod(0o600)
    replace_file(file, NEW, new_file_mode=0o644)
    assert file.read_bytes() == NEW.encode()
    assert stat.S_IMODE(file.stat().st_mode) == 0o600


@POSIX
def test_the_text_is_never_written_where_others_can_read_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = config(tmp_path)
    file.chmod(0o600)
    modes: list[int] = []
    real = os.fsync

    def fsync(handle: int) -> None:  # When the text is in the temporary file.
        modes.append(stat.S_IMODE(os.fstat(handle).st_mode))
        real(handle)

    monkeypatch.setattr("os.fsync", fsync)
    replace_file(file, NEW)
    assert modes == [0o600]


def test_a_temporary_name_that_is_taken_is_skipped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = config(tmp_path)
    taken = tmp_path / ".horkos.yaml.taken.tmp"
    taken.write_text("someone else's\n", encoding="utf-8")
    names = iter(["taken", "free"])

    def token_hex(_: int) -> str:
        return next(names)

    monkeypatch.setattr("secrets.token_hex", token_hex)
    replace_file(file, NEW)
    assert file.read_bytes() == NEW.encode()
    assert taken.read_text(encoding="utf-8") == "someone else's\n"
