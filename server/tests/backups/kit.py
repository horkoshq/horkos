"""The backup tests' kit: a project's state folder with a ledger, its backups, the state's exact
bytes to compare, hand-built archives for the hostile cases, and age when it's installed."""

import gzip
import io
import json
import os
import shutil
import subprocess
import tarfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest

from horkos.backups import Keys, Sources, Target, Verified, create_backup
from horkos.backups.contents import DIGEST, LEDGER, MANIFEST, PROJECT
from horkos.backups.manifest import ProjectFacts, digest_line
from horkos.backups.prepare import Request
from horkos.ledger import LedgerReader, LedgerStore, StoredEvent, iter_events
from horkos.rooms import Create
from horkos.state import LEDGER_NAME
from horkos.state.projects import PROJECT_FILE, Project, write_project
from tests.files.records_kit import WHO, record, services
from tests.ledger.helpers import FakeClock, fill

NOW = datetime(2026, 12, 13, 9, 30, tzinfo=UTC)
CONFIG = "version: 1\nproject:\n  name: Acme\n"


@dataclass(frozen=True)
class Built:
    """A project: its config folder, its state folder, and what a backup of it reads."""

    root: Path
    config: Path
    state: Path

    @property
    def ledger(self) -> Path:
        return self.state / LEDGER_NAME

    @property
    def project(self) -> ProjectFacts:
        return ProjectFacts(self.state.name, "Acme", str(self.config))

    def sources(self, **options: bool) -> Sources:
        return Sources(self.state, self.ledger, self.config / "horkos.yaml", ("roles/a.md",),
                       **options)  # fmt: skip

    def request(self, backup: Path, keys: Keys | None = None, other: bool = False) -> Request:
        return Request(backup, keys, self.sources(), self.project, other_project=other)

    def add(self, count: int) -> None:
        """Append `count` more events."""
        with LedgerStore.open(self.ledger) as store:
            fill(store, count)


def add_files(built: Built, *contents: bytes, room: str = "R-1") -> list[str]:
    """Record each of `contents` in `room`, made first if it's missing, as an upload does: the
    bytes kept in files/sha256/, then the record in the ledger. Returns their SHA-256."""
    clock, found = FakeClock(), list[str]()
    with LedgerStore.open(built.ledger, clock=clock) as ledger:
        books = services(ledger, built.state, 10**9, clock)
        while books.rooms.book.find(room) is None:
            books.rooms.handle(Create(**WHO))
        for data in contents:
            with books.files.store.upload("plan.md") as upload:
                upload.write(data)
                stored = upload.finish()
            books.files.handle(record(room, stored))
            found.append(stored.sha256)
    return found


def files_bytes(state: Path) -> dict[str, bytes]:
    """Every file under the state folder's files/, by its path there, with its exact bytes."""
    folder = state / "files"
    return {
        p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()
    }


def build(root: Path, events: int = 5, name: str = "acme-0a1b2c") -> Built:
    """A project in `root`, with a state folder named `name` holding `events` events."""
    config, state = root / "project", root / "home" / "projects" / name
    (config / "roles").mkdir(parents=True)
    (config / "horkos.yaml").write_text(CONFIG, encoding="utf-8")
    (config / "roles" / "a.md").write_text("# Reviewer\n", encoding="utf-8")
    state.mkdir(parents=True, mode=0o700)
    write_project(Project(state, config, "Acme", NOW, NOW))
    with LedgerStore.create(state / LEDGER_NAME) as store:
        if events:
            fill(store, events)
    return Built(root, config, state)


def backup(built: Built, keys: Keys | None = None, folder: Path | None = None,
           prefix: str = "acme", **options: bool) -> Verified:  # fmt: skip
    """A verified backup of `built`, into `folder` or the state folder's backups/."""
    target = Target(folder or built.state / "backups", prefix=prefix)
    return create_backup(built.sources(**options), built.project, target, keys)


def state_bytes(state: Path) -> dict[str, bytes]:
    """Every file a restore can change, with its exact bytes: the state folder as it stands.

    Any read-only open of a WAL ledger, as the pre-restore backup's and every horkos ledger
    command's, leaves an empty ledger.db-wal and a ledger.db-shm, SQLite's shared-memory index,
    which holds no data (https://sqlite.org/walformat.html). So -shm is left out, and -wal counts
    only when it holds something."""
    names = (LEDGER_NAME, PROJECT_FILE, f"{LEDGER_NAME}-wal")
    found = {name: (state / name).read_bytes() for name in names if (state / name).is_file()}
    if not found.get(f"{LEDGER_NAME}-wal", b"x"):
        del found[f"{LEDGER_NAME}-wal"]
    return found


def events(ledger: Path) -> list[StoredEvent]:
    """Every event in the ledger at `ledger`, as replay reads them."""
    reader = LedgerReader.open(ledger)
    try:
        return list(iter_events(reader))
    finally:
        reader.close()


def members(path: Path) -> list[tuple[tarfile.TarInfo, bytes]]:
    """Every member of the plain backup at `path`, with its bytes."""
    with tarfile.open(path, "r:gz") as tar:
        found: list[tuple[tarfile.TarInfo, bytes]] = []
        for info in tar.getmembers():
            data = tar.extractfile(info)
            found.append((info, data.read() if data is not None else b""))
        return found


def regular(name: str, data: bytes) -> tuple[tarfile.TarInfo, bytes]:
    info = tarfile.TarInfo(name)
    info.size, info.mode = len(data), 0o600
    return info, data


def write_archive(path: Path, entries: Iterable[tuple[tarfile.TarInfo, bytes]]) -> Path:
    """A gzip tar archive at `path` holding `entries` exactly, in order, whatever they are."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for info, data in entries:
            tar.addfile(info, io.BytesIO(data) if info.isreg() else None)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(buffer.getvalue()))
    return path


type Edit = Callable[[dict[str, object]], None]


def rebuilt(source: Path, target: Path, *, manifest: Edit | None = None,
            change: dict[str, bytes] | None = None, digest: bool = True,
            extra: Iterable[tuple[tarfile.TarInfo, bytes]] = ()) -> Path:  # fmt: skip
    """A copy of the backup `source` at `target`, with its manifest edited by `manifest`, members
    replaced by `change`, `extra` members after the manifest, and its digest made again unless
    `digest` is False: an archive verify reads past the manifest of, to the case under test."""
    found = {info.name: data for info, data in members(source)}
    document = json.loads(found[MANIFEST])
    if manifest is not None:
        manifest(document)
    data = (json.dumps(document, indent=2, sort_keys=True) + "\n").encode()
    entries = [regular(MANIFEST, data), *extra]
    for name, old in found.items():
        if name not in (MANIFEST, DIGEST):
            entries.append(regular(name, (change or {}).get(name, old)))
    entries.append(regular(DIGEST, digest_line(data) if digest else found[DIGEST]))
    return write_archive(target, entries)


def age_or_skip() -> None:
    """Skip unless age 1.3 or later and its batchpass plugin are installed. CI installs them and
    sets HORKOS_AGE_TESTS=require, so there a missing age fails the test instead."""
    from horkos.backups.age import age_tool, batchpass
    from horkos.backups.errors import BackupError

    try:
        age_tool()
        age_tool("age-keygen")
        batchpass()
    except BackupError as error:
        if os.environ.get("HORKOS_AGE_TESTS") == "require":
            pytest.fail(f"HORKOS_AGE_TESTS=require, and {error.what}")
        pytest.skip(f"needs age: {error.what}")


def age_key(folder: Path, quantum: bool = False) -> tuple[Path, str]:
    """A new age identity file in `folder`, and its public key."""
    age_or_skip()
    keygen = shutil.which("age-keygen")
    assert keygen is not None
    path = folder / f"key-{'pq' if quantum else 'x25519'}.txt"
    subprocess.run([keygen, f"-pq={str(quantum).lower()}", "-o", str(path)], check=True,  # noqa: S603
                   capture_output=True, timeout=60)  # fmt: skip
    public = next(line.split(": ", 1)[1] for line in path.read_text().splitlines()
                  if line.startswith("# public key: "))  # fmt: skip
    return path, public


__all__ = ["LEDGER", "PROJECT"]
