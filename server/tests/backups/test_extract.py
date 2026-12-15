"""Reading a backup's archive in one pass: manifest first, every member checked and hashed, the
digest last, only what the target names written, and the caps counted on the uncompressed bytes."""

import gzip
import io
import json
import tarfile
from pathlib import Path

import pytest

from horkos.backups import contents as c
from horkos.backups.errors import VerifyFailed
from horkos.backups.extract import Counting, walk
from horkos.backups.manifest import digest_line
from horkos.backups.manifest_read import parse
from tests.backups.kit import backup, build, members, rebuilt, regular, write_archive

type Entries = list[tuple[tarfile.TarInfo, bytes]]


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One plain backup, with its config, for every test here to read: never changed."""
    return backup(build(tmp_path_factory.mktemp("extract"), events=4)).path


@pytest.fixture
def where(tmp_path: Path) -> Path:
    (tmp_path / "where").mkdir()
    return tmp_path / "where"


def refused(archive: Path, where: Path) -> VerifyFailed:
    """Walk `archive`, writing every member into a folder of its own in `where`: it must fail."""
    into = where / archive.name
    with pytest.raises(VerifyFailed) as caught:
        walk(archive, where, lambda name: into / name)
    assert caught.value.what.startswith(f"The backup {archive} failed the check ")
    return caught.value


def remade(made: Path, target: Path, drop: str, edit: bool = True) -> Path:
    """`made` without the member `drop`, and without its manifest entry when `edit`."""
    found: Entries = [each for each in members(made) if each[0].name not in (drop, c.DIGEST)]
    document = json.loads(found[0][1])
    if edit:
        document["files"] = [each for each in document["files"] if each["path"] != drop]
    data = json.dumps(document).encode()
    return write_archive(
        target, [regular(c.MANIFEST, data), *found[1:], regular(c.DIGEST, digest_line(data))]
    )


def test_a_backup_is_read_whole_and_only_the_ledger_written_where_asked(
    made: Path, where: Path
) -> None:
    walked = walk(made, where, lambda name: where / "ledger.db" if name == c.LEDGER else None)
    found = {info.name: data for info, data in members(made)}
    assert walked.manifest_bytes == found[c.MANIFEST]
    assert walked.manifest == parse(found[c.MANIFEST])
    assert walked.written == {c.LEDGER: where / "ledger.db"}
    assert (where / "ledger.db").read_bytes() == found[c.LEDGER]
    assert [p.name for p in where.iterdir()] == ["ledger.db"]


def test_with_no_target_every_member_is_checked_and_nothing_written(
    made: Path, where: Path
) -> None:
    assert walk(made, where, lambda _: None).written == {}
    assert list(where.iterdir()) == []


def test_every_member_can_be_written_each_with_its_exact_bytes(made: Path, where: Path) -> None:
    walked = walk(made, where, lambda name: where / name)
    found = {info.name: data for info, data in members(made)}
    assert set(walked.written) == set(found) - {c.MANIFEST, c.DIGEST}
    assert all(path.read_bytes() == found[name] for name, path in walked.written.items())


@pytest.mark.parametrize("damage", ["not gzip", "empty gzip", "gzip of something else", "cut"])
def test_a_file_that_isnt_a_whole_gzip_tar_fails_the_archive_check(
    made: Path, where: Path, damage: str
) -> None:
    data, target = made.read_bytes(), where.parent / "damaged"
    damaged = {
        "not gzip": b"plain text, not a backup\n",
        "empty gzip": gzip.compress(b""),
        "gzip of something else": gzip.compress(b"x" * 2000),
        "cut": data[: len(data) // 2],
    }
    target.write_bytes(damaged[damage])
    error = refused(target, where)
    assert error.check == "archive"
    assert error.detail.startswith("it's truncated or isn't a gzip tar")
    assert list(where.iterdir()) == []


@pytest.mark.parametrize(
    "damage", ["trailer cut", "crc flipped", "bytes after gzip", "data after tar"]
)
def test_the_archive_is_read_to_its_end_so_gzips_crc_and_size_are_checked(
    made: Path, where: Path, damage: str
) -> None:
    """Every member can match the manifest while gzip's last 8 bytes, its CRC and size, are cut
    or wrong, or something hides after the archive's end: the archive check still fails."""
    data, target = made.read_bytes(), where.parent / "damaged"
    flipped = bytearray(data)
    flipped[-8] ^= 0x01
    damaged = {
        "trailer cut": data[:-8],
        "crc flipped": bytes(flipped),
        "bytes after gzip": data + b"hidden",
        "data after tar": gzip.compress(gzip.decompress(data) + b"hidden"),
    }
    target.write_bytes(damaged[damage])
    error = refused(target, where)
    assert error.check == "archive"
    if damage == "data after tar":
        assert error.detail == "it holds data after the archive's end."


def test_more_zero_padding_after_the_archives_end_is_still_a_whole_archive(
    made: Path, where: Path
) -> None:
    """Tar pads its end with zero blocks, and other tars pad more: zeros are no hidden data."""
    padded = where.parent / "padded"
    padded.write_bytes(gzip.compress(gzip.decompress(made.read_bytes()) + bytes(200_000)))
    assert walk(padded, where, lambda _: None).manifest.files


def test_the_manifest_must_come_first_as_a_regular_file(made: Path, where: Path) -> None:
    found = members(made)
    folder = tarfile.TarInfo(c.MANIFEST)
    folder.type = tarfile.DIRTYPE
    for entries in ([], found[1:], [(folder, b""), *found[1:]]):
        error = refused(write_archive(where.parent / "x", entries), where)
        assert (error.check, error.detail) == (
            "manifest",
            "manifest.json isn't the archive's first member.",
        )


def test_a_manifest_larger_than_any_backup_writes_is_refused_unread(
    made: Path, where: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(c, "MAX_MANIFEST", 100)
    error = refused(made, where)
    assert (error.check, error.detail) == (
        "size-caps",
        "manifest.json is larger than any backup writes.",
    )


def test_a_newer_format_fails_format_and_a_bad_manifest_fails_manifest(
    made: Path, where: Path
) -> None:
    newer = rebuilt(made, where.parent / "newer", manifest=lambda d: d.update(format=3))
    assert refused(newer, where).check == "format"
    bad = rebuilt(made, where.parent / "bad", manifest=lambda d: d.update(files="none"))
    error = refused(bad, where)
    assert (error.check, error.detail) == (
        "manifest",
        "manifest.json files is missing or isn't a list.",
    )


def test_nothing_may_follow_the_digest(made: Path, where: Path) -> None:
    found = members(made)
    extra = regular("config/late.md", b"late\n")
    error = refused(write_archive(where.parent / "x", [*found, extra]), where)
    assert (error.check, error.detail) == (
        "members",
        "config/late.md comes after manifest.sha256, the last member.",
    )


def test_the_digest_must_be_there_and_match_the_manifest(made: Path, where: Path) -> None:
    found = members(made)
    missing = refused(write_archive(where.parent / "x", found[:-1]), where)
    assert (missing.check, missing.detail) == (
        "manifest-hash",
        "manifest.sha256, the last member, is missing.",
    )
    wrong = rebuilt(
        made, where.parent / "y", manifest=lambda d: d.update(includes_logs=True), digest=False
    )
    assert (refused(wrong, where).check) == "manifest-hash"


def test_every_listed_file_and_the_ledger_must_be_there(made: Path, where: Path) -> None:
    role = remade(made, where.parent / "role", "config/roles/a.md", edit=False)
    assert refused(role, where).detail == "config/roles/a.md is missing."
    ledger = remade(made, where.parent / "ledger", c.LEDGER)
    assert refused(ledger, where).detail == "state/ledger.db is missing."


def test_a_header_past_its_budget_is_refused_before_tarfile_holds_it(
    made: Path, where: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("horkos.backups.extract.HEADER_BUDGET", 64 * 1024)
    info, data = regular("config/a.md", b"x")
    info.pax_headers = {"comment": "x" * 256 * 1024}
    error = refused(rebuilt(made, where.parent / "bomb", extra=[(info, data)]), where)
    assert (error.check, error.detail) == (
        "size-caps",
        "a header is larger than any backup writes.",
    )


def fail(check: str, detail: str) -> VerifyFailed:
    return VerifyFailed(check, detail, "bomb")


def test_counting_stops_a_read_past_the_budget_or_the_total(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    counting = Counting(io.BytesIO(b"x" * 100), fail)
    counting.budget = 10
    assert counting.read(10) == b"x" * 10
    assert counting.budget == 0
    with pytest.raises(VerifyFailed, match="a header is larger"):
        counting.read(1)
    monkeypatch.setattr(c, "MAX_TOTAL", 0)
    monkeypatch.setattr(c, "MAX_MANIFEST", 0)
    monkeypatch.setattr("horkos.backups.extract.HEADER_BUDGET", 20)
    unbudgeted = Counting(io.BytesIO(b"x" * 100), fail)
    assert unbudgeted.read(20) == b"x" * 20
    assert unbudgeted.total == 20
    with pytest.raises(VerifyFailed) as caught:
        unbudgeted.read()
    assert (caught.value.check, caught.value.detail) == (
        "size-caps",
        "it holds more than a backup can.",
    )
