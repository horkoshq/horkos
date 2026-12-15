"""Files in backups: a backup holds exactly the files its ledger records, never blocked by a lost
one; verify's files-match; and a restore that puts back the files with the ledger, all or nothing,
filling from this folder what the backup lacks. One danger per test."""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from horkos.backups import Verified, staging, verify_backup
from horkos.backups import contents as c
from horkos.backups.disk import remove_tree
from horkos.backups.errors import VerifyFailed
from horkos.backups.file_restore import count_files
from horkos.backups.manifest import digest_line
from horkos.backups.prepare import prepare
from horkos.backups.preview import files_words
from horkos.backups.restore import restore, undo_restore
from horkos.cli import app
from horkos.config import FilesSection
from horkos.files import FileService, start_files
from horkos.ledger import LedgerStore
from horkos.rooms import RoomService, load_book
from tests.backups.kit import (
    Built,
    add_files,
    backup,
    build,
    files_bytes,
    members,
    regular,
    write_archive,
)
from tests.files.records_kit import services
from tests.ledger.helpers import FakeClock
from tests.log_kit import Logs
from tests.rooms import kit as rooms_kit


def yes(_: object) -> None:
    """The confirmation, answered yes."""


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path, events=3)


def held(path: Path) -> set[str]:
    """The SHA-256 of each file member of the plain backup at `path`."""
    return {
        info.name.rsplit("/", 1)[1] for info, _ in members(path) if info.name.startswith(c.FILES)
    }


def stored(built: Built, sha256: str) -> Path:
    return built.state / "files" / "sha256" / sha256[:2] / sha256


def tree(folder: Path) -> dict[str, bytes | None]:
    """Everything under `folder`: each file with its bytes, each folder as None."""
    return {p.relative_to(folder).as_posix(): p.read_bytes() if p.is_file() else None
            for p in folder.rglob("*")}  # fmt: skip


Edit = Callable[[dict[str, Any]], None]
STRAY = b"# stray\n"
STRAY_HASH = hashlib.sha256(STRAY).hexdigest()


def remade(made: Path, target: Path, edit: Edit, drop: str = "", extra: bytes = b"",
           change: dict[str, bytes] | None = None) -> Path:  # fmt: skip
    """`made` with its manifest edited, the member `drop` left out, `extra` added as a file member
    with its manifest entry, and members' bytes replaced by `change`: for files-match to judge."""
    found = [(i.name, (change or {}).get(i.name, d)) for i, d in members(made)][1:-1]
    document = json.loads(members(made)[0][1])
    if extra:
        sha256 = hashlib.sha256(extra).hexdigest()
        found.append((f"{c.FILES}sha256/{sha256[:2]}/{sha256}", extra))
        document["files"].append({"path": found[-1][0], "size": len(extra), "sha256": sha256})
    document["files"] = [each for each in document["files"] if each["path"] != drop]
    edit(document)
    data = (json.dumps(document, indent=2, sort_keys=True) + "\n").encode()
    entries = [regular(name, part) for name, part in found if name != drop]
    return write_archive(target, [regular(c.MANIFEST, data), *entries,
                                  regular(c.DIGEST, digest_line(data))])  # fmt: skip


def as_format_1(made: Path, target: Path) -> Path:
    """`made` as a Horkos before backups held files would have written it: no file members."""

    def old(document: dict[str, Any]) -> None:
        document["format"] = 1
        del document["held_files"]
        document["files"] = [e for e in document["files"] if not e["path"].startswith(c.FILES)]

    found = [(i.name, d) for i, d in members(made)][1:-1]
    data = (json.dumps(_edited(made, old), indent=2, sort_keys=True) + "\n").encode()
    entries = [regular(name, part) for name, part in found if not name.startswith(c.FILES)]
    return write_archive(target, [regular(c.MANIFEST, data), *entries,
                                  regular(c.DIGEST, digest_line(data))])  # fmt: skip


def _edited(made: Path, edit: Edit) -> dict[str, Any]:
    document = json.loads(members(made)[0][1])
    edit(document)
    return document


def started(built: Built) -> FileService:
    """The file service as horkos serve starts it on `built`'s state folder: sweep and all."""
    clock = FakeClock()
    with LedgerStore.open(built.ledger, clock=clock) as ledger:
        rooms = RoomService(ledger, rooms_kit.settings(max_active=9), clock, rooms_kit.ZONE,
                            load_book(ledger.reader))  # fmt: skip
        return start_files(ledger, rooms, FilesSection(), built.state)


def test_a_backup_holds_exactly_the_recorded_files_once_each(built: Built) -> None:
    """The danger: a backup missing a recorded file, holding one twice, or holding bytes no record
    names, such as a refused upload's or an upload still being written."""
    one, two = add_files(built, b"# plan\n", b"# notes\n")
    add_files(built, b"# plan\n", room="R-2")  # The same bytes in another room: one member.
    stray = hashlib.sha256(b"refused").hexdigest()
    stored(built, stray).parent.mkdir(parents=True, exist_ok=True)
    stored(built, stray).write_bytes(b"refused")
    (built.state / "files" / "incoming" / "0a1b2c3d4e5f.part").write_bytes(b"half an up")
    made = backup(built)
    assert held(made.path) == {one, two}
    names = [info.name for info, _ in members(made.path)]
    assert names.count(f"{c.FILES}sha256/{one[:2]}/{one}") == 1
    assert made.manifest.held_files is not None
    assert (made.manifest.held_files.count, made.manifest.held_files.bytes) == (2, 15)


def test_an_upload_in_progress_is_left_alone_by_a_backup(built: Built) -> None:
    """The danger: a backup that clears incoming/ or touches files/, breaking an upload mid-way."""
    add_files(built, b"# plan\n")
    clock = FakeClock()
    with LedgerStore.open(built.ledger, clock=clock) as ledger:
        store = services(ledger, built.state, 10**9, clock).files.store
        with store.upload("draft.md") as upload:
            upload.write(b"# half")
            before = tree(built.state / "files")
            assert any(name.endswith(".part") for name in before)
            backup(built)
            assert tree(built.state / "files") == before
            upload.write(b" and the rest\n")
            assert upload.finish().size == len(b"# half and the rest\n")


def test_a_missing_and_a_damaged_file_are_left_out_and_reported_never_fatal(
    built: Built, logs: Logs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The danger: one lost file refusing the whole backup, leaving the room with none, or a
    lost file left out without anyone being told. One that can't be read counts as missing."""
    files = add_files(built, b"# lost\n", b"# locked\n", b"# damaged\n", b"# kept\n")
    lost, locked, damaged, kept = files
    stored(built, lost).unlink()
    stored(built, damaged).write_bytes(b"# other!\n")
    real = hashlib.file_digest

    def unreadable(file: Any, digest: str) -> Any:
        if Path(file.name).name == locked:
            raise PermissionError("injected: it can't be read")
        return real(file, digest)

    monkeypatch.setattr(hashlib, "file_digest", unreadable)
    made = backup(built)
    assert made.manifest.held_files is not None
    assert made.manifest.held_files.missing == tuple(sorted((lost, locked)))
    assert made.manifest.held_files.damaged == (damaged,)
    assert held(made.path) == {kept}
    assert logs.one("backup.files_skipped")["fields"] == {
        "path": str(made.path), "project": "acme-0a1b2c", "missing": 2, "damaged": 1}  # fmt: skip
    assert not [sha for sha in files if sha in logs.text]
    result = CliRunner().invoke(app, ["backup", "--ledger", str(built.ledger), "--output",
                                      str(built.root / "cli")], env={"COLUMNS": "300"})  # fmt: skip
    assert result.exit_code == 0, result.stderr
    assert ("Warning: 2 files the ledger records were left out: they're missing from "
            "files/sha256/. Their records stay;") in result.stdout  # fmt: skip
    assert ("Warning: 1 file the ledger records was left out: its bytes in files/sha256/ don't "
            "match.") in result.stdout  # fmt: skip


def test_a_ledger_with_no_files_gives_no_file_member(built: Built) -> None:
    """The danger: an empty state/files/ entry, or a stray one, in a backup with nothing to hold."""
    made = backup(built)
    assert not [i.name for i, _ in members(made.path) if i.name.startswith("state/files")]
    assert made.manifest.held_files is not None
    assert made.manifest.held_files.count == 0


@pytest.mark.parametrize(
    "case", ["removed", "added", "counts", "misnamed", "old-with-files", "stray-left-out"]
)
def test_files_that_disagree_with_the_ledger_fail_files_match(
    built: Built, case: str, tmp_path: Path
) -> None:
    """The danger: a backup trusted while it lacks a file its ledger records, holds one it
    doesn't, holds other bytes under a file's name, or says it holds what it doesn't."""
    one, _ = add_files(built, b"# plan\n", b"# notes\n")
    made = backup(built).path
    name = f"{c.FILES}sha256/{one[:2]}/{one}"
    target = tmp_path / f"{case}.horkos-backup"
    if case == "removed":
        remade(made, target, lambda _: None, drop=name)
        said = f"the ledger records {one} and the archive doesn't hold it."
    elif case == "added":
        remade(made, target, lambda _: None, extra=STRAY)
        said = f"the archive holds {hashlib.sha256(STRAY).hexdigest()}, and the ledger"
    elif case == "stray-left-out":
        remade(made, target, lambda d: d["held_files"]["missing"].append(STRAY_HASH))
        said = f"the manifest says {STRAY_HASH} was left out, and the ledger doesn't record it."
    elif case == "counts":
        remade(made, target, lambda d: d["held_files"].update(count=3))
        said = "held_files says 3 files, 15 bytes; the archive holds 2, 15 bytes."
    elif case == "misnamed":
        other = hashlib.sha256(STRAY).hexdigest()

        def misname(document: dict[str, Any]) -> None:
            entry = next(e for e in document["files"] if e["path"] == name)
            entry.update(size=len(STRAY), sha256=other)
            document["held_files"]["bytes"] += len(STRAY) - 7

        remade(made, target, misname, change={name: STRAY})
        said = f"the member named {one} holds the bytes of {other}."
    else:

        def old(document: dict[str, Any]) -> None:
            document["format"] = 1
            del document["held_files"]

        remade(made, target, old)
        said = "a format 1 backup holds no files, and it holds "
    (tmp_path / "w").mkdir()
    with pytest.raises(VerifyFailed) as caught:
        verify_backup(target, None, tmp_path / "w")
    assert caught.value.check == "files-match"
    assert caught.value.detail.startswith(said)


def test_files_left_out_and_a_format_1_backup_pass_files_match(
    built: Built, tmp_path: Path
) -> None:
    """The danger: verify refusing a backup that says honestly what it left out, or every backup
    made before backups held files."""
    lost, _ = add_files(built, b"# lost\n", b"# kept\n")
    stored(built, lost).unlink()
    made = backup(built).path
    (tmp_path / "w").mkdir()
    assert "files-match" in verify_backup(made, None, tmp_path / "w").checks
    old = as_format_1(made, tmp_path / "old.horkos-backup")
    (tmp_path / "w2").mkdir()
    found = verify_backup(old, None, tmp_path / "w2")
    assert (found.manifest.format, found.manifest.held_files) == (1, None)
    assert "files-match" in found.checks


def test_a_restore_puts_back_exactly_the_backups_files(built: Built, logs: Logs) -> None:
    """The danger: a restore whose ledger names files that aren't there, or that keeps files the
    restored ledger doesn't record, so the next start sweeps or misses them."""
    one, two = add_files(built, b"# plan\n", b"# notes\n")
    made = backup(built).path
    expected = files_bytes(built.state)
    add_files(built, b"# added since\n")
    done = restore(built.request(made), yes)
    assert (done.files.held, done.files.filled, done.files.missing) == (2, 0, 0)
    assert files_bytes(built.state) == expected
    service = started(built)
    assert not logs.events("files.swept")
    assert not logs.events("files.missing")
    with service.store.open_file(one) as file:
        assert file.read() == b"# plan\n"
    assert service.store.has(two)


def test_a_format_1_backup_is_filled_from_this_folder(
    built: Built, logs: Logs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The danger: an old backup restoring records whose bytes are still here but left behind,
    a file in neither place stopping the restore instead of being counted, or a file that went
    or changed between the count and the copy taken in with the wrong bytes."""
    one, two, gone, changed = add_files(built, b"# plan\n", b"# notes\n", b"# gone\n", b"# was\n")
    old = as_format_1(backup(built).path, built.root / "old.horkos-backup")
    stored(built, gone).unlink()
    stored(built, changed).write_bytes(b"# now\n")
    prepared = prepare(built.request(old))
    try:
        words = files_words(count_files(prepared.verified, built.state), True)
    finally:
        remove_tree(prepared.work)
    assert words == (
        "0 in the backup (made before backups held files), 2 taken from this folder, "
        "2 missing from both: their records stay, and downloading one will fail"
    )
    real = staging.fillable

    def raced(verified: Verified, state: Path) -> list[str]:  # As if both were there when counted.
        return [*real(verified, state), gone, changed]

    monkeypatch.setattr(staging, "fillable", raced)
    done = restore(built.request(old), yes)
    assert (done.files.held, done.files.filled, done.files.missing) == (0, 2, 2)
    fields = logs.one("restore.completed")["fields"]
    assert fields["files_missing"] == 2  # pyright: ignore[reportIndexIssue]
    assert set(files_bytes(built.state)) == {f"sha256/{s[:2]}/{s}" for s in (one, two)}
    started(built)
    assert logs.one("files.missing")["fields"] == {"count": 2}


def test_undo_after_a_restore_brings_the_files_back(built: Built) -> None:
    """The danger: undoing a restore that brings back the ledger but loses the files since."""
    add_files(built, b"# plan\n")
    made = backup(built).path
    add_files(built, b"# added since\n")
    before = files_bytes(built.state)
    restore(built.request(made), yes)
    assert files_bytes(built.state) != before
    undo_restore(built.state, lambda path: built.request(path, other=True), yes)
    assert files_bytes(built.state) == before
