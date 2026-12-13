"""journal.py: the restore journal written durably and read back, the swap item by item, and
roll_back, which goes by the files and not the journal, so it's right after any step and
running it twice changes nothing."""

import json
from pathlib import Path

import pytest

from horkos.backups import journal as journal_module
from horkos.backups.journal import JOURNAL, Item, Journal, read_journal, roll_back, swap

OLD, NEW = b"the current ledger", b"the backup's ledger"


def started(tmp_path: Path, *items: Item) -> tuple[Journal, Path]:
    """A state folder and a journal in it, with each item's file staged."""
    state = tmp_path / "state"
    folder = state / ".restore-0a1b2c3d"
    (folder / "staged").mkdir(parents=True)
    journal = Journal(folder, "0a1b2c3d", "/b/acme.horkos-backup", "/b/pre.horkos-backup",
                      list(items))  # fmt: skip
    for item in items:
        (journal.staged / item.name).write_bytes(NEW + item.name.encode())
        if item.had_original:
            (state / item.name).write_bytes(OLD + item.name.encode())
    return journal, state


def test_a_journal_reads_back_as_it_was_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    written: list[str] = []

    def watch(journal: Journal) -> None:
        written.append(journal.status)

    monkeypatch.setattr(journal_module, "AFTER_WRITE", watch)
    journal, _ = started(tmp_path, Item("ledger.db", True, "placed"), Item("project.json", False))
    journal.write()
    assert read_journal(journal.folder) == journal
    document = json.loads((journal.folder / JOURNAL).read_text(encoding="utf-8"))
    assert "folder" not in document
    assert document["status"] == "swapping"
    assert document["items"][1] == {"name": "project.json", "had_original": False,
                                     "state": "pending"}  # fmt: skip
    journal.status = "done"
    journal.write()
    assert read_journal(journal.folder) == journal
    assert written == ["swapping", "done"]
    left = sorted(p.name for p in journal.folder.iterdir())  # In any order: the OS chooses.
    assert left == [JOURNAL, "staged"]  # No temporary left.


@pytest.mark.parametrize(
    "data",
    [
        None,
        b"{not json",
        b"[]",
        b'{"id": "x"}',
        b'{"id": "x", "backup": "b", "pre_restore": "", "items": 3, "status": "done"}',
        b'{"id": "x", "backup": "b", "pre_restore": "", "items": [{"name": "a"}], "status": "x"}',
        b"\xff\xfe{",
    ],
    ids=["missing", "broken", "a-list", "no-items", "items-a-number", "item-short", "not-utf8"],
)
def test_a_journal_that_cant_be_read_is_none(tmp_path: Path, data: bytes | None) -> None:
    if data is not None:
        (tmp_path / JOURNAL).write_bytes(data)
    assert read_journal(tmp_path) is None


def test_swap_moves_each_file_aside_then_puts_the_staged_one_in_place(tmp_path: Path) -> None:
    journal, state = started(tmp_path, Item("ledger.db", True), Item("project.json", False))
    seen: list[tuple[str, str, bool]] = []

    def before_place(item: Item) -> None:
        on_disk = read_journal(journal.folder)
        assert on_disk is not None
        seen.append((item.name, on_disk.items[journal.items.index(item)].state,
                     (state / item.name).exists()))  # fmt: skip

    swap(journal, state, before_place)
    assert seen == [("ledger.db", "moved-aside", False), ("project.json", "moved-aside", False)]
    assert [item.state for item in journal.items] == ["placed", "placed"]
    assert (state / "ledger.db").read_bytes() == NEW + b"ledger.db"
    assert (state / "project.json").read_bytes() == NEW + b"project.json"
    assert (journal.previous / "ledger.db").read_bytes() == OLD + b"ledger.db"
    assert not (journal.previous / "project.json").exists()
    assert not list(journal.staged.iterdir())


def test_roll_back_after_a_whole_swap_puts_back_exactly_what_was_there(tmp_path: Path) -> None:
    journal, state = started(tmp_path, Item("ledger.db", True), Item("project.json", False))
    swap(journal, state, lambda _: None)
    did = roll_back(journal, state)
    assert did == ["removed the restored project.json", "put back ledger.db"]
    assert (state / "ledger.db").read_bytes() == OLD + b"ledger.db"
    assert not (state / "project.json").exists()
    on_disk = read_journal(journal.folder)
    assert on_disk is not None
    assert on_disk.status == "rolled-back"
    assert roll_back(journal, state) == []  # Twice changes nothing.
    assert (state / "ledger.db").read_bytes() == OLD + b"ledger.db"
    assert not (state / "project.json").exists()


def test_roll_back_before_anything_moved_changes_nothing(tmp_path: Path) -> None:
    journal, state = started(tmp_path, Item("ledger.db", True), Item("project.json", False))
    journal.write()
    assert roll_back(journal, state) == []
    assert (state / "ledger.db").read_bytes() == OLD + b"ledger.db"
    assert not (state / "project.json").exists()
    assert (journal.staged / "project.json").exists()


def test_roll_back_between_moving_aside_and_placing(tmp_path: Path) -> None:
    """A crash after the current file went to previous/, before the staged one moved in."""
    journal, state = started(tmp_path, Item("ledger.db", True))
    journal.items[0].state = "moved-aside"
    journal.previous.mkdir()
    (state / "ledger.db").rename(journal.previous / "ledger.db")
    assert roll_back(journal, state) == ["put back ledger.db"]
    assert (state / "ledger.db").read_bytes() == OLD + b"ledger.db"


def test_a_new_file_whose_staged_copy_is_still_there_is_someone_elses(tmp_path: Path) -> None:
    """had_original False, nothing placed yet, but a file by that name appeared: it's kept."""
    journal, state = started(tmp_path, Item("project.json", False))
    (state / "project.json").write_bytes(b"not ours")
    assert roll_back(journal, state) == []
    assert (state / "project.json").read_bytes() == b"not ours"
