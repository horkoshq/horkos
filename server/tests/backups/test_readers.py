"""The readers: each INCLUDED entry's files copied into the work folder, hashed on the way, owner
only; role files only by names a backup can hold and never through a link; logs only when asked."""

import hashlib
import stat
import sys
from pathlib import Path

import pytest

from horkos.backups import contents as c
from horkos.backups import readers
from horkos.backups.contents import Member, Sources
from tests.backups.kit import Built, build


def link(target: Path, at: Path) -> None:
    """Make a symlink, or skip the test where this system or user can't make one."""
    try:
        at.symlink_to(target)
    except OSError as error:  # Windows without Developer Mode or admin rights.
        pytest.skip(f"can't make a symlink here: {error}")


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path, events=3)


@pytest.fixture
def work(tmp_path: Path) -> Path:
    (tmp_path / "work").mkdir()
    return tmp_path / "work"


def check(member: Member, source: bytes) -> None:
    """`member`'s copy holds exactly `source`, with its size and SHA-256."""
    assert member.path.read_bytes() == source
    assert (member.size, member.sha256) == (len(source), hashlib.sha256(source).hexdigest())


def test_copy_in_copies_and_hashes_in_chunks_into_a_new_owner_only_file(
    tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(readers, "CHUNK", 7)
    data = bytes(range(256)) * 3
    (tmp_path / "source").write_bytes(data)
    member = readers.copy_in(tmp_path / "source", work, "config/roles/a.md")
    assert member.name == "config/roles/a.md"
    assert member.path.parent == work
    assert member.path.name != "a.md"
    assert len(member.path.name) == 32
    check(member, data)
    if sys.platform != "win32":
        assert stat.S_IMODE(member.path.stat().st_mode) == 0o600
    with pytest.raises(FileExistsError):  # Never over another copy.
        readers.copy_in(tmp_path / "source", work, "config/roles/a.md")


def test_the_ledger_is_read_through_the_snapshot(built: Built, work: Path) -> None:
    [member] = readers.read_ledger(built.sources(), work)
    assert (member.name, member.path) == (c.LEDGER, work / "ledger.db")
    check(member, member.path.read_bytes())


def test_project_json_is_read_when_there_is_one(built: Built, work: Path) -> None:
    [member] = readers.read_project(built.sources(), work)
    check(member, (built.state / "project.json").read_bytes())
    assert member.name == c.PROJECT
    (built.state / "project.json").unlink()
    assert readers.read_project(built.sources(), work) == []


def test_config_is_horkos_yaml_and_each_role_file_once_in_name_order(
    built: Built, work: Path
) -> None:
    (built.config / "roles" / "b.md").write_bytes(b"# B\n")  # Bytes: copied exactly, on any OS.
    sources = Sources(built.state, built.ledger, built.config / "horkos.yaml",
                      ("roles/b.md", "roles/a.md", "roles/b.md"))  # fmt: skip
    found = readers.read_config(sources, work)
    assert [each.name for each in found] == [
        "config/horkos.yaml",
        "config/roles/a.md",
        "config/roles/b.md",
    ]
    check(found[2], b"# B\n")


def test_a_role_file_that_is_missing_a_folder_a_link_or_outside_is_left_out(
    built: Built, work: Path
) -> None:
    (built.root / "secret.md").write_text("outside\n", encoding="utf-8")
    (built.config / "roles" / "folder.md").mkdir()
    if sys.platform != "win32":  # A name Windows can't hold: never in a backup, from anywhere.
        (built.config / "roles" / "CON.md").write_text("device\n", encoding="utf-8")
    link(built.root / "secret.md", built.config / "roles" / "link.md")
    roles = ("roles/gone.md", "roles/folder.md", "roles/link.md", "../secret.md", "roles/CON.md")
    sources = Sources(built.state, built.ledger, built.config / "horkos.yaml", roles)
    assert [each.name for each in readers.read_config(sources, work)] == ["config/horkos.yaml"]
    assert not [p for p in work.iterdir() if p.read_bytes() == b"outside\n"]


def test_config_is_left_out_with_no_config_or_without_a_config_file(
    built: Built, work: Path
) -> None:
    assert readers.read_config(built.sources(with_config=False), work) == []
    no_file = Sources(built.state, built.ledger, None, ("roles/a.md",))
    assert readers.read_config(no_file, work) == []
    assert list(work.iterdir()) == []


def test_logs_are_read_only_when_asked_each_file_but_no_folder_or_link(
    built: Built, work: Path
) -> None:
    logs = built.state / "logs"
    assert readers.read_logs(built.sources(with_logs=True), work) == []  # No logs folder yet.
    logs.mkdir()
    (logs / "b.jsonl").write_bytes(b"b\n")
    (logs / "a.jsonl").write_bytes(b"a\n")
    (logs / "old").mkdir()
    (built.root / "other.log").write_bytes(b"other\n")
    link(built.root / "other.log", logs / "c.jsonl")
    assert readers.read_logs(built.sources(), work) == []  # Not asked.
    found = readers.read_logs(built.sources(with_logs=True), work)
    assert [each.name for each in found] == ["logs/a.jsonl", "logs/b.jsonl"]
    check(found[0], b"a\n")


def test_every_reader_gives_only_names_a_backup_holds(built: Built, work: Path) -> None:
    (built.state / "logs").mkdir()
    (built.state / "logs" / "horkos.jsonl").write_bytes(b"{}\n")
    sources = built.sources(with_logs=True)
    found = [m for reader in readers.READERS.values() for m in reader(sources, work)]
    names = [m.name for m in found if isinstance(m, Member)]
    assert names == [
        c.LEDGER,
        c.PROJECT,
        "config/horkos.yaml",
        "config/roles/a.md",
        "logs/horkos.jsonl",
    ]
    assert all(c.member_problem(name) is None for name in names)
