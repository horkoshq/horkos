"""A backup's name and its archive: the first free name for its time, and one pass that writes
the manifest first, each member hashed again as it streams in, the digest last, nothing about its
maker."""

import hashlib
import io
import tarfile
from datetime import UTC, datetime
from pathlib import Path

import pytest

from horkos.backups import archive, disk
from horkos.backups.contents import DIGEST, LEDGER, MANIFEST, Member
from horkos.backups.errors import BackupError
from horkos.backups.manifest import FileEntry, LedgerFacts, Manifest, ProjectFacts, digest_line
from tests.backups.kit import members

WHEN = datetime(2026, 12, 13, 15, 30, 0, tzinfo=UTC)
STEM = "acme-20261213T153000Z"


def test_a_name_is_the_prefix_and_the_utc_time(tmp_path: Path) -> None:
    assert archive.name_for(tmp_path / "missing", "acme", WHEN, False) == f"{STEM}.horkos-backup"
    assert archive.name_for(tmp_path, "pre-restore", WHEN, True) == (
        "pre-restore-20261213T153000Z.horkos-backup.age"
    )


def test_a_taken_name_even_one_still_partial_gets_the_next_number(tmp_path: Path) -> None:
    (tmp_path / f"{STEM}.horkos-backup").touch()
    assert archive.name_for(tmp_path, "acme", WHEN, False) == f"{STEM}-2.horkos-backup"
    (tmp_path / f".{STEM}-2.horkos-backup.partial").touch()  # Another backup, being written.
    (tmp_path / f"{STEM}-3.horkos-backup.age").touch()  # Encrypted: another name.
    assert archive.name_for(tmp_path, "acme", WHEN, False) == f"{STEM}-3.horkos-backup"
    assert archive.name_for(tmp_path, "acme", WHEN, True) == f"{STEM}.horkos-backup.age"


def written(
    tmp_path: Path, contents: dict[str, bytes], *, sha: dict[str, str] | None = None
) -> Path:
    """An archive in `tmp_path` of `contents`, each a member, through write_archive."""
    found: list[Member] = []
    for n, (name, data) in enumerate(contents.items()):
        (tmp_path / str(n)).write_bytes(data)
        digest = (sha or {}).get(name) or hashlib.sha256(data).hexdigest()
        found.append(Member(name, tmp_path / str(n), len(data), digest))
    files = tuple(FileEntry(each.name, each.size, each.sha256) for each in found)
    facts = LedgerFacts(1, 0, 0, 0, None)
    manifest = Manifest(1, "1.0", WHEN, ProjectFacts(None, None, None), facts, False, False, files)
    with (tmp_path / "out.tar.gz").open("wb") as file:
        archive.write_archive(file, manifest, found)
    return tmp_path / "out.tar.gz"


def test_the_archive_holds_the_manifest_first_each_member_then_the_digest(tmp_path: Path) -> None:
    contents = {LEDGER: b"ledger bytes" * 100, "config/horkos.yaml": b"version: 1\n"}
    found = members(written(tmp_path, contents))
    names = [info.name for info, _ in found]
    assert names == [MANIFEST, LEDGER, "config/horkos.yaml", DIGEST]
    data = {info.name: data for info, data in found}
    assert data[LEDGER] == contents[LEDGER]
    assert data["config/horkos.yaml"] == b"version: 1\n"
    assert data[DIGEST] == digest_line(data[MANIFEST])


def test_every_member_is_a_regular_0600_file_with_the_manifests_time_and_no_owner(
    tmp_path: Path,
) -> None:
    for info, _ in members(written(tmp_path, {LEDGER: b"x"})):
        assert info.isreg()
        assert info.mode == 0o600
        assert info.mtime == int(WHEN.timestamp())
        assert (info.uid, info.gid, info.uname, info.gname) == (0, 0, "", "")


def test_a_member_that_changed_since_it_was_copied_fails_the_backup(tmp_path: Path) -> None:
    with pytest.raises(BackupError) as caught:
        written(tmp_path, {LEDGER: b"now"}, sha={LEDGER: hashlib.sha256(b"before").hexdigest()})
    assert caught.value.code == "backup.failed"
    assert caught.value.what == f"{LEDGER} changed while it was backed up."
    assert caught.value.fix == "try again. Nothing was changed."


def test_the_archive_is_gzip(tmp_path: Path) -> None:
    path = written(tmp_path, {LEDGER: b"x"})
    assert path.read_bytes()[:2] == b"\x1f\x8b"
    with tarfile.open(path, "r:gz") as tar:
        assert tar.getnames()[0] == MANIFEST


def test_send_copies_the_whole_file_in_chunks_and_flushes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(disk, "CHUNK", 10)
    data = bytes(range(256)) * 2
    (tmp_path / "backup").write_bytes(data)

    class Out(io.BytesIO):
        flushed = 0

        def flush(self) -> None:
            self.flushed += 1

    out = Out()
    archive.send(tmp_path / "backup", out)
    assert out.getvalue() == data
    assert out.flushed == 1
