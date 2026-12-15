"""Uploads: the size limit at its exact byte, an empty file, an exception or a full disk mid-upload,
a block left without finish(), a kind files.kinds leaves out, and what's logged. Each leaves
nothing behind: no .part file and nothing in sha256/."""

import errno
from pathlib import Path
from typing import BinaryIO

import pytest

import horkos.files.store as store_module
from horkos.config import FilesSection
from horkos.files import FileRefused, FileStore, Stored
from horkos.files.errors import too_large
from tests.log_kit import Logs

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 56
NAME = "Quokka-Zephyr secret plans.png"
"""A name to look for in every log record: it must be in none."""


def nothing_left(store: FileStore) -> None:
    assert list(store.incoming.iterdir()) == []
    assert list(store.stored.iterdir()) == []


def put(store: FileStore, name: str, *chunks: bytes) -> Stored:
    with store.upload(name) as upload:
        for chunk in chunks:
            upload.write(chunk)
        return upload.finish()


def refusal(store: FileStore, name: str, *chunks: bytes) -> FileRefused:
    with pytest.raises(FileRefused) as caught:
        put(store, name, *chunks)
    nothing_left(store)
    return caught.value


def test_a_file_of_exactly_max_bytes_is_kept(tmp_path: Path) -> None:
    store = FileStore.open(tmp_path, FilesSection(max_bytes=1024))
    stored = put(store, "notes.txt", b"a" * 1000, b"b" * 24)
    assert (stored.size, stored.kind, stored.existed) == (1024, "text", False)


def test_one_byte_past_max_bytes_is_refused_at_that_write(tmp_path: Path) -> None:
    """The danger: a huge upload written whole before it's refused, or a part of it left."""
    store = FileStore.open(tmp_path, FilesSection(max_bytes=1024))
    with store.upload("notes.txt") as upload:
        upload.write(b"a" * 1000)
        (part,) = store.incoming.iterdir()
        with pytest.raises(FileRefused) as caught:
            upload.write(b"b" * 25)
        upload._file.flush()  # pyright: ignore[reportPrivateUsage]
        assert part.stat().st_size == 1000  # Nothing past the limit was written.
    assert (caught.value.code, caught.value.status) == ("files.too-large", 413)
    limit = "The file is larger than files.max_bytes, 0.001 MiB (1024 bytes)."
    assert caught.value.what == limit
    assert caught.value.fix == (
        "send a smaller file, or raise files.max_bytes in horkos.yaml, then restart the server."
    )
    assert too_large(26_214_400).what.endswith("25 MiB (26214400 bytes).")
    nothing_left(store)


def test_an_empty_file_is_refused(tmp_path: Path) -> None:
    store = FileStore.open(tmp_path, FilesSection())
    found = refusal(store, "empty.txt")
    empty = ("files.empty", 422, "The file is empty: it has no bytes.")
    assert (found.code, found.status, found.what) == empty


def test_an_exception_mid_upload_leaves_nothing(tmp_path: Path) -> None:
    """The danger: a dropped connection leaving half a file where a stored one would be."""
    store = FileStore.open(tmp_path, FilesSection())

    def dropped() -> None:
        with store.upload("shot.png") as upload:
            upload.write(PNG)
            raise ConnectionResetError("the client went away")

    with pytest.raises(ConnectionResetError):
        dropped()
    nothing_left(store)


def test_leaving_without_finish_leaves_nothing(tmp_path: Path) -> None:
    store = FileStore.open(tmp_path, FilesSection())
    with store.upload("shot.png") as upload:
        upload.write(PNG)
    nothing_left(store)


class FullDisk:
    """A file whose disk is full: every write raises ENOSPC."""

    def __init__(self, real: BinaryIO) -> None:
        self.real = real

    def write(self, data: bytes) -> int:
        raise OSError(errno.ENOSPC, "No space left on device")

    def close(self) -> None:
        self.real.close()


def test_a_full_disk_is_disk_full_and_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = FileStore.open(tmp_path, FilesSection())
    real = store_module.new_private

    def full(path: Path) -> FullDisk:
        return FullDisk(real(path))

    monkeypatch.setattr(store_module, "new_private", full)
    found = refusal(store, "shot.png", PNG)
    assert (found.code, found.status) == ("files.disk-full", 507)
    assert found.fix == "free some space on that disk, then send the file again."


def test_another_os_error_is_raised_as_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = FileStore.open(tmp_path, FilesSection())

    def denied(file: BinaryIO) -> None:
        raise PermissionError(errno.EACCES, "denied")

    monkeypatch.setattr("horkos.files.upload.sync_file", denied)
    with pytest.raises(PermissionError):
        put(store, "shot.png", PNG)
    nothing_left(store)


def test_a_kind_files_kinds_leaves_out_is_refused(tmp_path: Path) -> None:
    """The danger: turning images off in horkos.yaml and still keeping images."""
    store = FileStore.open(tmp_path, FilesSection(kinds=("text",)))
    found = refusal(store, "shot.png", PNG)
    assert (found.code, found.status) == ("files.format-refused", 415)
    assert found.what == "The file is a PNG, and files.kinds leaves image out."
    assert found.fix == ("send UTF-8 text, or add image to files.kinds in horkos.yaml, then "
                         "restart the server.")  # fmt: skip
    text_off = FileStore.open(tmp_path / "other", FilesSection(kinds=("image", "pdf")))
    found = refusal(text_off, "notes.txt", b"plain words\n")
    assert found.what == "The file is UTF-8 text, and files.kinds leaves text out."
    assert found.fix.startswith("send PNG, JPEG, GIF or WebP images and PDFs, or add text")


def test_no_record_holds_a_file_name(tmp_path: Path, logs: Logs) -> None:
    """The danger: a log that keeps what people typed. Kept, refused and bad names alike."""
    store = FileStore.open(tmp_path, FilesSection())
    stored = put(store, NAME, PNG)
    with pytest.raises(FileRefused):
        put(store, NAME.replace(".png", ".pdf"), PNG)
    with pytest.raises(FileRefused):
        store.upload(NAME + "\u202e")
    assert logs.one("files.stored")["fields"] == {"sha256": stored.sha256[:12], "size": 64,
                                                  "kind": "image", "existed": False}  # fmt: skip
    assert [each["fields"] for each in logs.events("files.refused")] == [
        {"code": "files.name-mismatch", "size": 64},
        {"code": "files.bad-name", "size": 0},
    ]
    assert "Quokka" not in logs.text
    assert all("Quokka" not in str(record) for record in logs.files())
