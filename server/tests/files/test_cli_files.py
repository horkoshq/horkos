"""horkos files and horkos files check: read from the ledger and the store with no server running,
never changing the state folder, and printed so no name can drive the terminal."""

import hashlib
import json
from collections.abc import Generator
from dataclasses import dataclass
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.files import FileRecord, FileService
from horkos.files.check import stored_path
from horkos.rooms import Create
from tests.files import records_kit
from tests.server.kit import write_config
from tests.threads import kit

runner = CliRunner()


@dataclass
class Project:
    config: Path
    state: Path
    files: FileService

    def keep(self, content: str, name: str, room: str = "R-1") -> FileRecord:
        """Record `content` as `name` in `room`, its bytes in the store, as an upload leaves it."""
        record = self.files.handle(records_kit.record(room, records_kit.stored(content, name)))
        path = stored_path(self.state, record.record.sha256)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode())
        return record.record


@pytest.fixture
def project(tmp_path: Path) -> Generator[Project]:
    """A project with R-1 and R-2, written to its ledger as a stopped server left them."""
    config, state = write_config(tmp_path), tmp_path / "state"
    state.mkdir()
    with kit.books_in(state) as books:
        books.rooms.handle(Create(**kit.WHO))
        books.rooms.handle(Create(**kit.WHO))
        yield Project(config, state, records_kit.services(books.store, state, 10**9,
                                                          books.clock).files)  # fmt: skip


def listed(project: Project, *args: str) -> tuple[int, str, str]:
    return horkos(project, "files", "--room", "R-1", *args)


def horkos(project: Project, *args: str) -> tuple[int, str, str]:
    result = runner.invoke(app, ["--color=never", *args, "--config", str(project.config)])
    return result.exit_code, result.stdout, result.stderr


def test_files_lists_a_page_newest_first_with_usage(project: Project) -> None:
    """The danger: a list in the wrong order, a page that hides older files, a quota counted
    per record instead of per distinct file, or an empty room that says nothing useful."""
    a, b = project.keep("aaaa", "a.png"), project.keep("bbbbbb", "b.png")
    c = project.keep("aaaa", "c.png")  # The same bytes again: no more quota.
    code, out, _ = listed(project, "--limit", "2")
    lines = out.splitlines()
    assert code == 0
    assert lines[0] == (f"Older files in R-1. Run horkos files --room R-1 --before {b.id} to "
                        "see them.")  # fmt: skip
    assert lines[1].split()[:6] == ["·", c.id, "c.png", "4", "B", "image"]
    assert lines[1].split()[6:9] == ["by", "dana", "(token),"]
    assert lines[2].split()[1:3] == [b.id, "b.png"]
    assert lines[-1] == "R-1 holds 2 files, 10 B of its 1 GiB quota (0.0%)."
    _, older, _ = listed(project, "--limit", "2", "--before", b.id)
    assert [line.split()[1] for line in older.splitlines()[:-2]] == [a.id]
    _, none, _ = listed(project, "--before", str(a.seq))
    assert none == (f"No files before {a.seq} in R-1. Run horkos post --file <path> \"<text>\" "
                    "to add one.\n")  # fmt: skip
    assert horkos(project, "files", "--room", "R-2")[1] == (
        'R-2 has no files yet. Run horkos post --file <path> "<text>" to add one.\n')  # fmt: skip
    assert listed(project, "--before", "R-1")[0] == 2
    document = json.loads(listed(project, "--limit", "2", "--json")[1])
    assert set(document) == {"command", "ok", "room", "files", "usage", "before"}
    assert [each["id"] for each in document["files"]] == [c.id, b.id]
    assert (document["usage"], document["before"]) == ({"bytes": 10, "quota": 2**30}, b.id)


def test_a_whole_store_passes(project: Project) -> None:
    project.keep("aaaa", "a.png")
    code, out, _ = horkos(project, "files", "check")
    assert (code, out) == (0, "Checked 1 recorded file (4 B), every byte hashed: all whole.\n")


def test_missing_and_damaged_files_fail_with_every_id_naming_them(project: Project) -> None:
    """The danger: a lost file reported under one of its ids only, so a restore misses one, or a
    check that passes while a download would answer 404."""
    a, b = project.keep("aaaa", "a.png"), project.keep("aaaa", "copy\x1b[2J.png", "R-2")
    damaged = project.keep("bbbbbb", "b.png")
    stored_path(project.state, a.sha256).unlink()
    stored_path(project.state, damaged.sha256).write_bytes(b"bbbbbbb")
    code, out, err = horkos(project, "files", "check")
    lines = out.splitlines()
    assert code == 1
    assert lines[0].split()[:2] == ["✗", "missing"]
    assert lines[0].endswith(f"{a.id} and {b.id} (R-1, R-2): missing from files/sha256/.")
    assert lines[1].strip() == "named a.png, copy[U+001B][2J.png"
    assert lines[2].endswith(f"{damaged.id} (R-1): damaged: its bytes or its size no longer "
                             "match its record.")  # fmt: skip
    assert err.splitlines() == [
        "error: 2 of 2 recorded files have problems, every byte hashed.",
        "fix: restore a backup that holds them, with horkos restore; horkos backup show lists "
        "what a backup holds.",
    ]
    document = json.loads(horkos(project, "files", "check", "--json")[1])
    assert (document["ok"], document["mode"], document["recorded"]) == (False, "full", 2)
    assert document["missing"] == [{"sha256": a.sha256, "files": [a.id, b.id]}]
    assert document["damaged"] == [{"sha256": damaged.sha256, "files": [damaged.id]}]


def test_unrecorded_bytes_and_incoming_parts_are_notes(project: Project) -> None:
    """The danger: an upload in progress, or bytes the next start removes, failing a check."""
    project.keep("aaaa", "a.png")
    stray = hashlib.sha256(b"never recorded").hexdigest()
    stored_path(project.state, stray).parent.mkdir(parents=True)
    stored_path(project.state, stray).write_bytes(b"never recorded")
    (project.state / "files" / "incoming" / "0123456789ab.part").write_bytes(b"half")
    code, out, _ = horkos(project, "files", "check")
    assert code == 0
    assert out.splitlines()[0].split()[:5] == ["·", "note", "1", "stored", "file"]
    assert "14 B: the bytes of refused or unfinished uploads." in out.splitlines()[0]
    assert out.splitlines()[1].split()[:5] == ["·", "note", "1", "part", "in"]
    document = json.loads(horkos(project, "files", "check", "--json")[1])
    assert (document["unrecorded"], document["in_progress"]) == ({"count": 1, "bytes": 14}, 1)


def test_quick_reads_no_bytes(project: Project, monkeypatch: pytest.MonkeyPatch) -> None:
    """The danger: --quick hashing every file anyway, or a full check that misses changed bytes
    of the right size, which only reading them shows."""
    changed = project.keep("aaaa", "a.png")
    stored_path(project.state, changed.sha256).write_bytes(b"aaab")
    full = horkos(project, "files", "check")
    monkeypatch.setattr("horkos.files.check.hashlib.file_digest", None)  # Hashing fails it.
    code, out, _ = horkos(project, "files", "check", "--quick")
    assert full[0] == 1
    assert (code, out) == (0, "Checked 1 recorded file (4 B), presence and size only (--quick): "
                              "all whole.\n")  # fmt: skip
    assert json.loads(horkos(project, "files", "check", "--quick", "--json")[1])["mode"] == "quick"


def test_the_checks_change_nothing_in_the_state_folder(project: Project) -> None:
    """The danger: a read that clears incoming/ under an upload in progress, or sweeps, moves or
    writes anything, as opening the file store would."""
    project.keep("aaaa", "a.png")
    gone = stored_path(project.state, project.keep("bb", "b.png").sha256)
    gone.unlink()
    gone.mkdir()  # A folder where a file should be: missing, and left as it is.
    (project.state / "files" / "incoming" / "0123456789ab.part").write_bytes(b"half")

    def snapshot() -> dict[str, tuple[int, bytes]]:
        """Every file but ledger.db-shm, SQLite's shared-memory index of the WAL, where every
        reader of the ledger marks what it reads: its lock state, not the ledger's data."""
        return {str(p.relative_to(project.state)): (p.stat().st_mtime_ns, p.read_bytes())
                for p in sorted(project.state.rglob("*"))
                if p.is_file() and p.name != "ledger.db-shm"}  # fmt: skip

    before = snapshot()
    for args in (["files", "check"], ["files", "check", "--quick"], ["files"]):
        horkos(project, *args)
    assert snapshot() == before
