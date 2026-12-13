"""A backup restored gives back the same history: every event, every numbered sequence, the same
fold. Plain, by passphrase and to a key. A backup taken while another process appends is one real
moment of the ledger. And a backup is an ordinary age file: the age CLI reads Horkos's, and
Horkos restores one age made by hand.
"""

import shutil
import subprocess
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from hypothesis import given, settings
from hypothesis import strategies as st

from horkos.backups import Keys, verify_backup
from horkos.backups.restore import restore
from horkos.backups.snapshot import integrity, ledger_problems
from horkos.ledger import LedgerStore
from horkos.ledger.connect import open_reader
from horkos.secrets import SecretValue
from tests.backups.kit import Built, age_key, age_or_skip, backup, build, events
from tests.ledger.helpers import FakeClock
from tests.ledger.properties.strategies import Op, replayed, run, runs
from tests.state.processes import Process

type Row = tuple[int, int, str, str, int, str, object, str | None]


def rows(ledger: Path) -> list[Row]:
    """Every field of every event: seq, time, stream, type, version, actor, payload, key."""
    return [(e.seq, e.time, e.stream, e.type, e.version, e.actor, e.payload, e.key)
            for e in events(ledger)]  # fmt: skip


def sequences(ledger: Path) -> list[tuple[str, int]]:
    connection = open_reader(ledger)
    try:
        return list(connection.execute("SELECT name, last FROM sequences ORDER BY name"))
    finally:
        connection.close()


def folded(ledger: Path) -> object:
    with LedgerStore.open(ledger) as store:
        return replayed(store)


@contextmanager
def project(ops: list[Op]) -> Generator[Built]:
    """A project whose ledger holds what `ops` appended, in a folder of its own: one per example."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        built = build(Path(folder), events=0)
        with LedgerStore.open(built.ledger, clock=FakeClock()) as store:
            run(store, ops)
        yield built


def round_trip(ops: list[Op], keys: Keys | None, reading: Keys | None) -> None:
    """Back up the ledger `ops` made, add more, restore the backup: all is as it was backed up.
    Horkos's own syncs are skipped here: this is about what's restored, and the crash tests in
    test_restore_safety.py are about what survives a crash. SQLite's own syncs still run."""
    with project(ops) as built, patch("os.fsync"):
        expected = (rows(built.ledger), sequences(built.ledger), folded(built.ledger))
        made = backup(built, keys).path
        built.add(3)
        restore(built.request(made, reading), lambda _: None)
        assert (rows(built.ledger), sequences(built.ledger), folded(built.ledger)) == expected


@given(runs())
def test_a_restored_backup_gives_back_every_event_sequence_and_fold(ops: list[Op]) -> None:
    round_trip(ops, None, None)


@settings(max_examples=3)
@given(runs(max_ops=6))
def test_the_same_holds_through_a_passphrase(ops: list[Op]) -> None:
    age_or_skip()
    secret = SecretValue("a passphrase made for this test")
    round_trip(ops, Keys(passphrase=secret), Keys(passphrase=secret))


@settings(max_examples=5)
@given(runs(max_ops=6), st.booleans())
def test_the_same_holds_through_a_key(ops: list[Op], quantum: bool) -> None:
    age_or_skip()
    with tempfile.TemporaryDirectory() as folder:
        key, public = age_key(Path(folder), quantum)
        round_trip(ops, Keys(recipients=(public,)), Keys(identities=(key,)))


def test_a_backup_while_another_process_appends_is_one_real_moment(tmp_path: Path) -> None:
    """The writer commits batches of three steadily; the backup holds a prefix of the final
    ledger, whole batches only, and passes every check."""
    built = build(tmp_path, events=0)
    built.ledger.unlink()  # The writer makes it, with the ledger's real settings.
    writer = Process(str(Path(__file__).parents[1] / "ledger/properties/crash_writer.py"),
                     str(built.ledger))  # fmt: skip
    try:
        assert int(writer.line()) >= 1
        made = backup(built)
        for _ in range(5):
            writer.line()  # It went on writing after the backup.
    finally:
        writer.kill()
    work = tmp_path / "work"
    work.mkdir()
    verified = verify_backup(made.path, None, work)
    assert integrity(work / "ledger.db") == []
    assert ledger_problems(work / "ledger.db") == []
    inside, final = rows(work / "ledger.db"), rows(built.ledger)
    assert 0 < len(inside) < len(final)
    assert inside == final[: len(inside)]
    assert len(inside) % 3 == 0 == verified.manifest.ledger.events % 3


def test_the_age_cli_decrypts_a_horkos_backup(tmp_path: Path) -> None:
    age_or_skip()
    built = build(tmp_path)
    key, public = age_key(tmp_path)
    plain, locked = backup(built).path, backup(built, Keys(recipients=(public,))).path
    age = shutil.which("age")
    assert age is not None
    out = tmp_path / "out.tar.gz"
    subprocess.run([age, "-d", "-i", str(key), "-o", str(out), str(locked)], check=True,  # noqa: S603
                   capture_output=True, timeout=60)  # fmt: skip
    work = tmp_path / "w"
    work.mkdir()
    opened = verify_backup(out, None, work)
    assert opened.manifest.ledger == verify_backup(plain, None, tmp_path).manifest.ledger


def test_a_tar_encrypted_by_hand_with_age_restores(tmp_path: Path) -> None:
    age_or_skip()
    built = build(tmp_path, events=4)
    key, public = age_key(tmp_path)
    plain = backup(built).path
    by_hand = tmp_path / "by-hand.horkos-backup.age"
    age = shutil.which("age")
    assert age is not None
    subprocess.run([age, "-e", "-r", public, "-o", str(by_hand), str(plain)], check=True,  # noqa: S603
                   capture_output=True, timeout=60)  # fmt: skip
    before = events(built.ledger)
    built.add(2)
    restore(built.request(by_hand, Keys(identities=(key,))), lambda _: None)
    assert events(built.ledger) == before
