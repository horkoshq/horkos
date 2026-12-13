"""The checks on one member before a byte of it is read, its bytes streamed through SHA-256 into a
new owner-only file or nowhere, a file that fails its hash removed, and no write outside `where`."""

import hashlib
import stat
import sys
import tarfile
from pathlib import Path

import pytest

from horkos.backups import contents as c
from horkos.backups import members as m
from horkos.backups.errors import VerifyFailed
from horkos.backups.manifest import FileEntry, LedgerFacts, Manifest, ProjectFacts, digest_line
from tests.backups.kit import NOW, regular, write_archive

ROLE = b"# Reviewer\n"


def link(target: Path, at: Path) -> None:
    """Make a symlink, or skip the test where this system or user can't make one."""
    try:
        at.symlink_to(target, target_is_directory=target.is_dir())
    except OSError as error:  # Windows without Developer Mode or admin rights.
        pytest.skip(f"can't make a symlink here: {error}")


def listing(**files: bytes) -> Manifest:
    """A manifest listing `files`, by member name with / written as __."""
    entries = tuple(
        FileEntry(name.replace("__", "/"), len(data), hashlib.sha256(data).hexdigest())
        for name, data in files.items()
    )
    facts = LedgerFacts(1, 0, 0, 0, None)
    return Manifest(1, "1.0", NOW, ProjectFacts(None, None, None), facts, True, False, entries)


MANIFEST = listing(config__roles__a=ROLE)


def fail(check: str, detail: str) -> VerifyFailed:
    return VerifyFailed(check, detail, "acme.horkos-backup")


def refused(info: tarfile.TarInfo, where: Path, seen: set[str] | None = None) -> VerifyFailed:
    with pytest.raises(VerifyFailed) as caught:
        m.check_member(info, where, MANIFEST, seen or set(), fail)
    return caught.value


def member(name: str, size: int, kind: bytes = tarfile.REGTYPE) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.size, info.type = size, kind
    return info


def test_a_listed_regular_file_of_its_size_passes_as_does_the_digest(tmp_path: Path) -> None:
    m.check_member(member("config/roles/a", len(ROLE)), tmp_path, MANIFEST, set(), fail)
    m.check_member(member(c.DIGEST, len(digest_line(b""))), tmp_path, MANIFEST, set(), fail)


@pytest.mark.parametrize(
    ("name", "said"),
    [
        ("../evil", "'../evil' is unexpected: it isn't a name a backup holds."),
        ("config/../evil", "'config/../evil' is unexpected: a part of it isn't a plain file name."),
        (c.MANIFEST, "'manifest.json' is unexpected: it comes twice."),
    ],
)
def test_a_name_no_backup_holds_or_a_second_manifest_is_refused(
    tmp_path: Path, name: str, said: str
) -> None:
    error = refused(member(name, 1), tmp_path)
    assert (error.check, error.detail) == ("member-names", said)


@pytest.mark.parametrize(
    "kind", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.DIRTYPE, tarfile.CHRTYPE]
)
def test_anything_but_a_regular_file_is_refused(tmp_path: Path, kind: bytes) -> None:
    error = refused(member("config/roles/a", 0, kind), tmp_path)
    assert error.check == "member-types"
    assert "links and devices are refused" in error.detail


def test_tarfiles_data_filter_is_a_second_guard(tmp_path: Path) -> None:
    where, outside = tmp_path / "where", tmp_path / "outside"
    where.mkdir()
    outside.mkdir()
    link(outside, where / "config")
    error = refused(member("config/roles/a", len(ROLE)), where)
    assert error.check == "member-types"
    assert error.detail.startswith("tarfile's data filter refused config/roles/a: ")


def test_a_member_twice_or_one_the_manifest_doesnt_list_is_refused(tmp_path: Path) -> None:
    twice = refused(member("config/roles/a", len(ROLE)), tmp_path, {"config/roles/a"})
    assert (twice.check, twice.detail) == ("members", "config/roles/a comes twice.")
    unlisted = refused(member("config/roles/b", len(ROLE)), tmp_path)
    assert (unlisted.check, unlisted.detail) == (
        "members",
        "config/roles/b isn't listed in the manifest.",
    )


def test_a_size_other_than_the_manifests_is_refused(tmp_path: Path) -> None:
    error = refused(member("config/roles/a", len(ROLE) + 1), tmp_path)
    assert (error.check, error.detail) == (
        "members",
        "config/roles/a is 12 bytes; the manifest says 11.",
    )


def test_the_size_caps_stop_a_member_too_large_too_many_or_a_digest_of_another_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert refused(member(c.DIGEST, len(digest_line(b"")) + 1), tmp_path).check == "size-caps"
    monkeypatch.setattr(c, "MAX_MEMBERS", 2)
    many = refused(member("config/roles/a", len(ROLE)), tmp_path, {"state/ledger.db", "x"})
    assert many.check == "size-caps"
    monkeypatch.setattr(c, "MAX_MEMBER", len(ROLE) - 1)
    large = refused(member("config/roles/a", len(ROLE)), tmp_path)
    assert (large.check, large.detail) == (
        "size-caps",
        "config/roles/a is larger than any backup writes.",
    )


@pytest.fixture
def archive(tmp_path: Path) -> Path:
    return write_archive(
        tmp_path / "a.tar.gz",
        [
            regular("config/roles/a", ROLE),
            regular("config/roles/b", b"changed\n"),
            regular(c.DIGEST, b"x"),
            (member("config/roles", 0, tarfile.DIRTYPE), b""),
        ],
    )


def test_copy_streams_the_member_in_chunks_into_a_new_owner_only_file(
    archive: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(m, "CHUNK", 3)
    path = tmp_path / "out" / "deep" / "a"
    with tarfile.open(archive, "r:gz") as tar:
        m.copy_member(tar, tar.getmember("config/roles/a"), MANIFEST, path, fail)
        assert path.read_bytes() == ROLE
        with pytest.raises(FileExistsError):  # Never over a file.
            m.copy_member(tar, tar.getmember("config/roles/a"), MANIFEST, path, fail)
    assert path.read_bytes() == ROLE
    if sys.platform != "win32":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


def test_copy_to_nowhere_only_checks_the_hash(archive: Path, tmp_path: Path) -> None:
    with tarfile.open(archive, "r:gz") as tar:
        m.copy_member(tar, tar.getmember("config/roles/a"), MANIFEST, None, fail)
        m.copy_member(tar, tar.getmember(c.DIGEST), MANIFEST, None, fail)  # Not listed: no hash.
        with pytest.raises(VerifyFailed) as caught:
            m.copy_member(
                tar, tar.getmember("config/roles/b"), listing(config__roles__b=b"x"), None, fail
            )
    assert caught.value.check == "members"
    assert list(tmp_path.iterdir()) == [archive]


def test_a_file_that_fails_its_hash_is_never_left_behind(archive: Path, tmp_path: Path) -> None:
    path = tmp_path / "b"
    with tarfile.open(archive, "r:gz") as tar, pytest.raises(VerifyFailed) as caught:
        m.copy_member(
            tar, tar.getmember("config/roles/b"), listing(config__roles__b=b"other\n"), path, fail
        )
    assert (caught.value.check, caught.value.detail) == (
        "members",
        "the SHA-256 of config/roles/b doesn't match the manifest.",
    )
    assert not path.exists()


def test_read_member_reads_a_regular_file_and_nothing_else(archive: Path) -> None:
    with tarfile.open(archive, "r:gz") as tar:
        assert m.read_member(tar, tar.getmember("config/roles/a")) == ROLE
        assert m.read_member(tar, tar.getmember("config/roles")) == b""


def test_inside_lets_through_only_a_path_in_where(tmp_path: Path) -> None:
    where = tmp_path / "where"
    (where / "in").mkdir(parents=True)
    assert m.inside(where, None, "config/a", fail) is None
    assert m.inside(where, where / "in" / "a", "config/a", fail) == where / "in" / "a"
    with pytest.raises(VerifyFailed) as caught:
        m.inside(where, where / ".." / "a", "config/a", fail)
    assert (caught.value.check, caught.value.detail) == (
        "member-names",
        f"config/a would be written outside {where}.",
    )
    link(tmp_path, where / "up")
    with pytest.raises(VerifyFailed):
        m.inside(where, where / "up" / "a", "config/a", fail)
