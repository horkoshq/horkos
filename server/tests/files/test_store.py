"""The store: the same bytes kept once, by two threads at once too; incoming/ cleared at open;
reading, checking and listing by hash, and a hash of any other shape refused; owner-only modes;
and the long-path refusal."""

import functools
import hashlib
import stat
import sys
import threading
from pathlib import Path

import pytest

from horkos.config import FilesSection
from horkos.files import FileStore, Stored
from horkos.state.paths import PathTooLong, path_too_long
from tests.log_kit import Logs

TEXT = "# Notes\n\nCafé ☕\n".encode()
DIGEST = hashlib.sha256(TEXT).hexdigest()


def put(store: FileStore, name: str, data: bytes) -> Stored:
    with store.upload(name) as upload:
        upload.write(data)
        return upload.finish()


def stored_files(store: FileStore) -> list[str]:
    return sorted(path.relative_to(store.folder).as_posix() for path in store.folder.rglob("*")
                  if path.is_file())  # fmt: skip


def test_the_same_bytes_are_kept_once(tmp_path: Path) -> None:
    """The danger: two copies of one file, or a second upload refused."""
    store = FileStore.open(tmp_path, FilesSection())
    first, again = put(store, "notes.md", TEXT), put(store, "notes again.md", TEXT)
    assert (first.sha256, first.existed, again.sha256, again.existed) == (
        DIGEST,
        False,
        DIGEST,
        True,
    )
    assert (again.name, again.media_type) == ("notes again.md", "text/plain; charset=utf-8")
    assert stored_files(store) == [f"sha256/{DIGEST[:2]}/{DIGEST}"]
    assert store.hashes() == [DIGEST]


def test_two_threads_uploading_the_same_bytes_both_finish(tmp_path: Path) -> None:
    """The danger: one of two identical uploads at once failing, or a torn file. On Windows the
    later os.replace lands on the file the first moved in."""
    store = FileStore.open(tmp_path, FilesSection())
    start, found = threading.Barrier(6), list[Stored]()

    def upload() -> None:
        with store.upload("スクリーンショット.md") as each:
            each.write(TEXT[:5])
            start.wait(10)
            each.write(TEXT[5:])
            found.append(each.finish())

    threads = [threading.Thread(target=upload) for _ in range(6)]
    for each in threads:
        each.start()
    for each in threads:
        each.join(30)
    assert [each.sha256 for each in found] == [DIGEST] * 6
    assert stored_files(store) == [f"sha256/{DIGEST[:2]}/{DIGEST}"]  # No name, no .part.
    assert store.verify(DIGEST)


def test_leftovers_in_incoming_are_cleared_at_open_and_logged(tmp_path: Path, logs: Logs) -> None:
    """The danger: half-written uploads from a crash piling up forever."""
    FileStore.open(tmp_path, FilesSection())
    incoming = tmp_path / "files" / "incoming"
    (incoming / "7c1e0b9a4f2d.part").write_bytes(b"half")
    (incoming / "odd").mkdir()
    (incoming / "odd" / "inside").write_bytes(b"x")
    FileStore.open(tmp_path, FilesSection())
    assert list(incoming.iterdir()) == []
    assert logs.one("files.incoming_cleared")["fields"] == {"count": 2}
    FileStore.open(tmp_path, FilesSection())
    assert len(logs.events("files.incoming_cleared")) == 1  # Nothing to clear: nothing logged.


def test_open_has_and_verify(tmp_path: Path) -> None:
    """The danger: a file changed on disk served as if it were what was uploaded."""
    store = FileStore.open(tmp_path, FilesSection())
    put(store, "notes.md", TEXT)
    with store.open_file(DIGEST) as file:
        assert file.read() == TEXT
    assert (store.has(DIGEST), store.verify(DIGEST)) == (True, True)
    path = store.path_of(DIGEST)
    path.write_bytes(b"!" + TEXT[1:])
    assert store.verify(DIGEST) is False
    other = hashlib.sha256(b"never kept").hexdigest()
    assert store.has(other) is False
    with pytest.raises(FileNotFoundError):
        store.open_file(other)


@pytest.mark.parametrize("bad", ["../x", "../" + "a" * 61, DIGEST.upper(), DIGEST[:63],
                                 DIGEST + "0", f"{DIGEST[:2]}/{DIGEST}", ""])  # fmt: skip
def test_a_hash_of_any_other_shape_never_becomes_a_path(tmp_path: Path, bad: str) -> None:
    """The danger: a hash from outside, such as ../x, reading a file outside the store."""
    store = FileStore.open(tmp_path, FilesSection())
    for call in (store.open_file, store.has, store.verify, store.path_of):
        with pytest.raises(ValueError, match="64 lowercase hex digits"):
            call(bad)


def test_hashes_lists_only_stored_files_and_logs_strays_once(tmp_path: Path, logs: Logs) -> None:
    """The danger: the sweep (P1.3-6b) taking a stray file for stored content, or tripping on it."""
    store = FileStore.open(tmp_path, FilesSection())
    put(store, "notes.md", TEXT)
    other = hashlib.sha256(b"x\n").hexdigest()
    put(store, "x.txt", b"x\n")
    (store.stored / "notes.txt").write_bytes(b"stray")
    (store.stored / DIGEST[:2] / "copy.bak").write_bytes(b"stray")
    (store.stored / "ab").mkdir(exist_ok=True)
    (store.stored / "ab" / other).write_bytes(b"x\n")  # A hash in the wrong folder.
    assert store.hashes() == sorted([DIGEST, other])
    assert logs.one("files.stray")["fields"] == {"count": 3}


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes; ACLs on Windows")
def test_every_folder_and_file_is_owner_only(tmp_path: Path) -> None:
    store = FileStore.open(tmp_path, FilesSection())
    put(store, "notes.md", TEXT)
    for path in (store.folder, store.stored, store.incoming, store.stored / DIGEST[:2]):
        assert stat.S_IMODE(path.stat().st_mode) == 0o700, path
    assert stat.S_IMODE(store.path_of(DIGEST).stat().st_mode) == 0o600


def test_a_path_too_long_for_windows_is_refused_at_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The danger: a store that opens, then fails on the first upload. Windows with long paths
    off is faked, as horkos.state.paths' tests do."""
    windows = functools.partial(path_too_long, platform="win32", enabled=lambda: False)
    monkeypatch.setattr("horkos.files.store.path_too_long", windows)
    FileStore.open(tmp_path / "short", FilesSection())  # Under the limit: opens.
    deep = tmp_path / ("d" * (190 - len(str(tmp_path.absolute())) - 1))
    with pytest.raises(PathTooLong) as caught:
        FileStore.open(deep, FilesSection())
    assert caught.value.path.name == "f" * 64
    assert caught.value.length > caught.value.limit == 259
    assert not (deep / "files").exists()
