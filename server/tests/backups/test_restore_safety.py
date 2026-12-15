"""Every way a restore could hurt someone's only copy of their history, one test each.

Each test is one danger, with what must hold: refused before anything changes, rolled back byte
for byte, or recovered after a crash to the whole old state or the whole new one, never a mix.
"""

import os
import stat
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any

import pytest

from horkos.access.formats import ACCESS_TOKEN
from horkos.backups import (
    BackupError,
    Keys,
    RestoreFailed,
    VerifyFailed,
    journal,
    staging,
    verify_backup,
)
from horkos.backups import apply as apply_module
from horkos.backups import contents as c
from horkos.backups.extract import walk
from horkos.backups.restore import restore, undo_restore
from horkos.secrets import SecretValue
from horkos.state import StateLock
from tests.backups.kit import (
    Built,
    add_files,
    age_key,
    age_or_skip,
    backup,
    build,
    events,
    files_bytes,
    rebuilt,
    regular,
    state_bytes,
)
from tests.log_kit import Logs
from tests.state.processes import Process, acquire_after_kill, holding


def yes(_: object) -> None:
    """The confirmation, answered yes."""


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path, events=5)


@pytest.fixture
def older(built: Built) -> Path:
    """A backup of the 5 events, before 7 more are added: restoring it loses those 7."""
    made = backup(built).path
    built.add(7)
    return made


def refused(built: Built, path: Path, code: str, *, other: bool = False) -> BackupError:
    """Restore `path`, which must be refused with `code`, and the state left byte for byte."""
    before = state_bytes(built.state)
    with pytest.raises(BackupError) as caught:
        restore(built.request(path, other=other), yes)
    assert caught.value.code == code, caught.value.what
    assert state_bytes(built.state) == before
    assert not list(built.state.glob(".restore-*"))
    assert not list(built.state.glob(".horkos-work-*"))
    assert not list((built.state / "backups").glob("pre-restore-*"))
    return caught.value


def test_a_restore_while_a_server_runs_is_refused(built: Built, older: Path) -> None:
    """A running server has the ledger open: replacing it under the server would lose writes."""
    with holding(built.state, "server") as server:
        assert server.line() == "held"
        error = refused(built, older, "state.locked")
    assert "horkos stop" in error.fix


def test_another_projects_backup_is_refused_without_other_project(
    tmp_path: Path, built: Built
) -> None:
    """Another project's history mixed into this one would be wrong, unless moving on purpose."""
    other = build(tmp_path / "other", events=3, name="other-9f9f9f")
    theirs = backup(other).path
    error = refused(built, theirs, "restore.other-project")
    assert "--other-project" in error.fix
    done = restore(built.request(theirs, other=True), yes)
    assert done.prepared.verified.manifest.ledger.events == 3


@pytest.mark.parametrize("what", ["format", "schema"])
def test_a_newer_format_or_schema_is_refused(built: Built, older: Path, what: str) -> None:
    """A newer Horkos's backup could hold what this one can't read: it would misread it."""

    def newer(document: dict[str, object]) -> None:
        if what == "format":
            document["format"] = 3
        else:
            ledger = document["ledger"]
            assert isinstance(ledger, dict)
            ledger["schema_version"] = 99  # pyright: ignore[reportUnknownMemberType]

    copy = rebuilt(older, built.root / "newer.horkos-backup", manifest=newer)
    refused(built, copy, "restore.newer-version")


@pytest.mark.parametrize(
    ("where", "check"),
    [("ledger", "members"), ("manifest", "manifest-hash"), ("hash file", "manifest-hash")],
)
def test_a_flipped_byte_is_refused_naming_the_check(
    built: Built, older: Path, where: str, check: str
) -> None:
    """A damaged backup restored would put damage in place of a good ledger."""
    target = built.root / "flipped.horkos-backup"
    if where == "ledger":
        data = bytearray(dict(_members(older))[c.LEDGER])
        data[200] ^= 0x01
        rebuilt(older, target, change={c.LEDGER: bytes(data)})
    elif where == "manifest":
        rebuilt(older, target, manifest=lambda d: d.update(horkos_version="0.0.1"), digest=False)
    else:
        rebuilt(older, target)
        _flip_digest(target)
    error = refused(built, target, "backup.verify-failed")
    assert isinstance(error, VerifyFailed)
    assert error.check == check


def test_a_truncated_archive_is_refused(built: Built, older: Path) -> None:
    """A copy cut short, by a full disk or a broken transfer, must never be half restored."""
    cut = built.root / "cut.horkos-backup"
    cut.write_bytes(older.read_bytes()[: older.stat().st_size // 2])
    error = refused(built, cut, "backup.verify-failed")
    assert isinstance(error, VerifyFailed)
    assert error.check == "archive"


def _evil(kind: str) -> tarfile.TarInfo:
    names = {"dotdot": "../evil", "absolute": "/var/evil", "nested": "config/../../evil",
             "unexpected": "state/evil.db", "backslash": "config\\..\\evil"}  # fmt: skip
    info = tarfile.TarInfo(names.get(kind, "config/evil"))
    if kind == "symlink":
        info.type, info.linkname = tarfile.SYMTYPE, "../../evil"
    elif kind == "hardlink":
        info.type, info.linkname = tarfile.LNKTYPE, "state/ledger.db"
    elif kind == "device":
        info.type, info.devmajor, info.devminor = tarfile.CHRTYPE, 1, 3
    elif kind == "folder":
        info.type = tarfile.DIRTYPE
    return info


EVIL = {"dotdot": "member-names", "absolute": "member-names", "nested": "member-names",
        "unexpected": "member-names", "backslash": "member-names", "symlink": "member-types",
        "hardlink": "member-types", "device": "member-types", "folder": "member-types",
        "unlisted": "members"}  # fmt: skip


@pytest.mark.parametrize("kind", EVIL)
def test_a_hostile_member_is_refused_and_nothing_is_written_outside(
    built: Built, older: Path, kind: str
) -> None:
    """An archive made to write outside the state folder could overwrite anything the user can."""
    info = _evil(kind)
    entry = regular(info.name, b"evil\n") if info.isreg() else (info, b"")
    hostile = rebuilt(older, built.root / "x" / "hostile.horkos-backup", extra=[entry])
    error = refused(built, hostile, "backup.verify-failed")
    assert isinstance(error, VerifyFailed)
    assert error.check == EVIL[kind]
    where = built.root / "x" / "a" / "b"
    where.mkdir(parents=True)
    with pytest.raises(VerifyFailed):  # Even a reader that would write every member.
        walk(hostile, where, lambda name: where / name)
    assert not [p for p in built.root.rglob("*evil*") if "hostile" not in p.name]


@pytest.mark.parametrize("cap", ["MAX_MEMBER", "MAX_TOTAL", "header"])
def test_a_decompression_bomb_is_refused(
    built: Built, older: Path, cap: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A small file that expands past any backup's size would fill the disk as it's read."""
    if cap == "header":
        monkeypatch.setattr("horkos.backups.extract.HEADER_BUDGET", 64 * 1024)
        info, data = regular("config/a.md", b"x")
        info.pax_headers = {"comment": "x" * 256 * 1024}  # Read whole by tarfile: a memory bomb.
        target = rebuilt(older, built.root / "bomb.horkos-backup", extra=[(info, data)])
    elif cap == "MAX_MEMBER":
        monkeypatch.setattr(c, "MAX_MEMBER", 1024)
        target = older
    else:
        monkeypatch.setattr(c, "MAX_TOTAL", 0)
        monkeypatch.setattr(c, "MAX_MANIFEST", 2048)
        monkeypatch.setattr("horkos.backups.extract.HEADER_BUDGET", 1024 * 16)
        target = older
    error = refused(built, target, "backup.verify-failed")
    assert isinstance(error, VerifyFailed)
    assert error.check == "size-caps"


def test_a_wrong_passphrase_or_a_missing_key_has_its_own_error(tmp_path: Path) -> None:
    """A wrong key must say so plainly, never look like a damaged backup or restore anything."""
    age_or_skip()
    built = build(tmp_path)
    locked = backup(built, Keys(passphrase=SecretValue("correct horse battery"))).path
    wrong = Keys(passphrase=SecretValue("wrong horse battery"))
    assert refused_with(built, locked, wrong) == "backup.wrong-passphrase"
    assert refused_with(built, locked, None) == "backup.encrypted-needs-key"
    key, public = age_key(tmp_path)
    (tmp_path / "other").mkdir()
    other, _ = age_key(tmp_path / "other")
    to_key = backup(built, Keys(recipients=(public,))).path
    assert refused_with(built, to_key, Keys(identities=(other,))) == "backup.wrong-key"
    assert refused_with(built, to_key, None) == "backup.encrypted-needs-key"
    (tmp_path / "w").mkdir()
    assert verify_backup(to_key, Keys(identities=(key,)), tmp_path / "w").encrypted


def refused_with(built: Built, path: Path, keys: Keys | None) -> str:
    before = state_bytes(built.state)
    with pytest.raises(BackupError) as caught:
        restore(built.request(path, keys), yes)
    assert state_bytes(built.state) == before
    return caught.value.code


def _fail_on(write: int) -> object:
    count = 0

    def hook(_: journal.Journal) -> None:
        nonlocal count
        count += 1
        if count == write:
            raise OSError(f"injected after journal write {write}")

    return hook


STEPS = ["after the pre-restore backup", "mid-staging", "at the checkpoint", "at the final check",
         *(f"after journal write {n}" for n in range(1, 9))]  # fmt: skip


@pytest.mark.parametrize("step", STEPS)
def test_a_failure_at_any_step_rolls_back_byte_for_byte(
    built: Built, older: Path, step: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A restore that stops part way must leave exactly what was there, never a mix: the files
    folder too, put back in place of the one placed for it."""
    add_files(built, b"# current\n")
    before, files = state_bytes(built.state), files_bytes(built.state)

    def boom(*_: object) -> None:
        raise OSError(f"injected {step}")

    def half(_: Path, where: Path, __: object) -> None:
        (where / "ledger.db").write_bytes(b"half a ledger")
        raise OSError("injected mid-staging")

    def unsound(*_: object) -> None:
        raise VerifyFailed("ledger-checks", "injected at the final check", "ledger.db")

    if step == "after the pre-restore backup":
        monkeypatch.setattr(apply_module, "stage", boom)
    elif step == "mid-staging":
        monkeypatch.setattr(staging, "walk", half)
    elif step == "at the checkpoint":
        monkeypatch.setattr(apply_module, "checkpoint", boom)
    elif step == "at the final check":
        monkeypatch.setattr(apply_module, "final_check", unsound)
    else:
        monkeypatch.setattr(journal, "AFTER_WRITE", _fail_on(int(step.rsplit(" ", 1)[1])))
    with pytest.raises(RestoreFailed) as caught:
        restore(built.request(older), yes)
    assert "rolled back" in caught.value.what
    assert state_bytes(built.state) == before
    assert files_bytes(built.state) == files
    assert not list(built.state.glob(".restore-*"))
    pre = sorted((built.state / "backups").glob("pre-restore-*"))
    assert len(pre) == 1
    assert str(pre[0]) in caught.value.what  # The second safety net.


def test_a_failed_rollback_keeps_the_journal_for_the_next_lock(
    built: Built, older: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When even putting things back fails, the journal must survive for recovery to finish."""
    before = state_bytes(built.state)
    monkeypatch.setattr(journal, "AFTER_WRITE", _fail_on(3))

    def stuck(*_: object) -> list[str]:
        raise OSError("injected: the rollback can't move a file")

    monkeypatch.setattr(apply_module, "roll_back", stuck)
    with pytest.raises(BackupError) as caught:
        restore(built.request(older), yes)
    assert caught.value.code == "restore.rollback-unfinished"
    assert len(list(built.state.glob(".restore-*/journal.json"))) == 1
    monkeypatch.setattr(journal, "AFTER_WRITE", None)
    with StateLock.acquire(built.state, "test"):
        pass
    assert state_bytes(built.state) == before
    assert not list(built.state.glob(".restore-*"))


CRASH_WRITES = 8
"""A restore of three items, ledger.db, project.json and files/, writes its journal eight times:
the start, then moved-aside and placed for each item, then done."""


def _crash(built: Built, backup_path: Path, step: int) -> None:
    child = Process("-m", "tests.backups.crash_restore", str(built.state), str(built.config),
                    str(backup_path), str(step))  # fmt: skip
    try:
        assert child.line() == f"written {step}", child.errors()
    finally:
        child.kill()


@pytest.mark.parametrize("step", range(1, CRASH_WRITES + 1))
def test_a_crash_at_any_swap_step_recovers_to_one_whole_state(built: Built, step: int) -> None:
    """A power cut mid-restore must leave the old state or the new one when Horkos next starts,
    the files folder with it: never a mix of two folders' files."""
    add_files(built, b"# kept\n")
    older = backup(built).path
    built.add(7)
    add_files(built, b"# added since\n")
    before, files = state_bytes(built.state), files_bytes(built.state)
    _crash(built, older, step)
    assert len(list(built.state.glob(".restore-*/journal.json"))) == 1
    with acquire_after_kill(built.state, "serve"):  # As horkos serve takes it.
        pass
    after = state_bytes(built.state)
    assert not list(built.state.glob(".restore-*"))
    if step < CRASH_WRITES:
        assert after == before  # The old state, byte for byte.
        assert files_bytes(built.state) == files
    else:
        assert after["ledger.db"] == dict(_members(older))[c.LEDGER]  # The new one, whole.
        assert set(after) == {"ledger.db", "project.json"}
        held = {
            name.removeprefix(c.FILES) for name, _ in _members(older) if name.startswith(c.FILES)
        }
        assert set(files_bytes(built.state)) == held


def test_undo_brings_back_the_exact_state_and_undoing_it_brings_back_the_restore(
    built: Built, older: Path
) -> None:
    """A restore of the wrong backup must be reversible, and so must the reversal. A backup's
    ledger is a snapshot, the same events in a fresh file, so the events are what's compared."""
    project = (built.state / "project.json").read_bytes()
    before = events(built.ledger)
    restore(built.request(older), yes)
    restored = events(built.ledger)
    assert [e.seq for e in restored] == [1, 2, 3, 4, 5]
    assert len(before) == 12
    undo_restore(built.state, lambda path: built.request(path, other=True), yes)
    assert events(built.ledger) == before
    assert (built.state / "project.json").read_bytes() == project
    undo_restore(built.state, lambda path: built.request(path, other=True), yes)
    assert events(built.ledger) == restored


def test_the_pre_restore_backup_is_verified_and_its_failure_stops_the_restore(
    built: Built, older: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without a good copy of what's there, a restore must not touch it."""
    done = restore(built.request(older), yes)
    assert done.pre_restore is not None
    (built.root / "w").mkdir()
    assert verify_backup(done.pre_restore, None, built.root / "w").manifest.ledger.events == 12
    built.add(1)
    before = state_bytes(built.state)

    def broken(*_: object, **__: object) -> None:
        raise VerifyFailed("members", "injected", "pre-restore")

    monkeypatch.setattr("horkos.backups.create.verify_backup", broken)
    with pytest.raises(BackupError) as caught:
        restore(built.request(older), yes)
    assert caught.value.what.startswith("The pre-restore backup failed, so nothing was restored")
    assert state_bytes(built.state) == before
    assert len(list((built.state / "backups").glob("pre-restore-*"))) == 1  # No partial one.


def test_no_secret_passphrase_or_token_reaches_an_archive_or_the_logs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, logs: Logs
) -> None:
    """A backup is copied to other disks and places: anything secret in it would leak there."""
    age_or_skip()
    secret = "hk_" + os.urandom(12).hex()
    passphrase = "pp-" + os.urandom(12).hex()
    monkeypatch.setenv("HORKOS_SECRET_ACME_KEY", secret)
    built = build(tmp_path)
    (built.state / ACCESS_TOKEN).write_text(secret, encoding="utf-8")
    (built.state / "logs").mkdir()
    plain = backup(built, with_logs=True).path
    names = [name for name, _ in _members(plain)]
    assert ACCESS_TOKEN not in " ".join(names)
    assert all(secret.encode() not in data for _, data in _members(plain))
    seen: list[list[str]] = []
    real = subprocess.run

    def watched(command: list[str], **options: Any) -> subprocess.CompletedProcess[bytes]:
        seen.append(command)
        return real(command, **options)  # pyright: ignore[reportUnknownVariableType]

    monkeypatch.setattr("horkos.backups.age.subprocess.run", watched)
    locked = backup(built, Keys(passphrase=SecretValue(passphrase)), with_logs=True).path
    restore(built.request(locked, Keys(passphrase=SecretValue(passphrase))), yes)
    assert seen
    assert not [arg for command in seen for arg in command if passphrase in arg]
    token = built.state / ACCESS_TOKEN
    every = b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file() and p != token)
    assert passphrase.encode() not in every
    assert secret.encode() not in every
    assert logs.events("restore.completed")
    assert logs.events("backup.created")
    assert passphrase not in logs.text
    assert secret not in logs.text


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes; folder ACLs on Windows")
def test_backups_are_owner_only(built: Built) -> None:
    """A backup holds the whole history: other users on the machine must not read it."""
    made = backup(built).path
    assert stat.S_IMODE(made.stat().st_mode) == 0o600
    assert stat.S_IMODE(made.parent.stat().st_mode) == 0o700


def _members(path: Path) -> list[tuple[str, bytes]]:
    from tests.backups.kit import members

    return [(info.name, data) for info, data in members(path)]


def _flip_digest(path: Path) -> None:
    from tests.backups.kit import members, write_archive

    entries = members(path)
    info, data = entries[-1]
    flipped = bytearray(data)
    flipped[0] = ord("0") if flipped[0] != ord("0") else ord("1")
    write_archive(path, [*entries[:-1], (info, bytes(flipped))])
