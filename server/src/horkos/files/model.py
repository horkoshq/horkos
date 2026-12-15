"""FileRecord and FileBook: what a recorded file is, and every record at once.

Each is a frozen value, built by evolve (horkos.files.evolve) from the ledger's file events, and
by nothing else. Unlike messages, records are held in memory: files are far fewer than messages,
and every upload's decision needs its room's usage. A record is a few hundred bytes, so 100,000
files is tens of MB.

Copying a whole mapping on every change, as the other books do, would make a rebuild quadratic:
about three minutes for 100,000 records. So the book keeps its mappings on Shelf, which splits
one into 256 buckets and copies only the bucket a change lands in: 1.4 seconds for 100,000, as
measured on 14 Dec 2026, behind the same functions ADR-0010 asks for.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Any

BUCKETS = 256
_NONE: Mapping[object, object] = MappingProxyType({})


@dataclass(frozen=True, slots=True)
class Shelf[K, V]:
    """A frozen mapping that copies one of its 256 buckets on each change, never the whole.
    Equal when it holds the same items, in the same process (str hashes differ between runs)."""

    buckets: tuple[Mapping[K, V], ...] = field(default=(_NONE,) * BUCKETS)  # type: ignore[assignment]

    def get(self, key: K) -> V | None:
        return self.buckets[hash(key) % BUCKETS].get(key)

    def with_item(self, key: K, value: V) -> "Shelf[K, V]":
        at = hash(key) % BUCKETS
        bucket = MappingProxyType({**self.buckets[at], key: value})
        return Shelf((*self.buckets[:at], bucket, *self.buckets[at + 1 :]))

    def __iter__(self) -> Iterator[K]:
        for bucket in self.buckets:
            yield from bucket

    def values(self) -> Iterator[V]:
        for bucket in self.buckets:
            yield from bucket.values()

    def __len__(self) -> int:
        return sum(len(bucket) for bucket in self.buckets)


EMPTY: Shelf[Any, Any] = Shelf()
"""A Shelf with nothing on it: frozen, so every new book can share it."""


@dataclass(frozen=True, slots=True)
class FileRecord:
    """One file recorded for one room: permanent, never edited or deleted here."""

    id: str
    """F-1042: files.id_prefix, a hyphen and `seq`. The seq is the id, so reading one is a
    primary-key lookup, and ids aren't consecutive. The prefix is display only."""
    seq: int
    room: str
    sha256: str
    """The stored bytes it names (horkos.files.store)."""
    size: int
    kind: str
    media_type: str
    name: str
    """The cleaned name it was uploaded with. Shown and downloaded under; never logged."""
    by: str
    via: str
    at: int
    """When it was recorded, in microseconds since 1970-01-01 UTC, as the ledger counts."""


@dataclass(frozen=True, slots=True)
class RoomFiles:
    """One room's files: its record seqs, oldest first, and its usage, the sum of the sizes of
    the distinct sha256 values it holds."""

    seqs: tuple[int, ...] = ()
    usage: int = 0


@dataclass(frozen=True, slots=True)
class FileBook:
    """Every record by seq; each room's files; each (room, sha256) a room holds, with its first
    record; each (room, sha256, name), for a same-name upload; the size of every sha256 some
    record names, for the sweep; and the creation keys seen, each with the record it made.
    `prefix` is files.id_prefix. Build a new book with `with_record`; never change one."""

    prefix: str = "F"
    records: Shelf[int, FileRecord] = EMPTY
    rooms: Shelf[str, RoomFiles] = EMPTY
    held: Shelf[tuple[str, str], int] = EMPTY
    names: Shelf[tuple[str, str, str], int] = EMPTY
    sizes: Shelf[str, int] = EMPTY
    keys: Shelf[str, FileRecord] = EMPTY

    def with_record(self, record: FileRecord, key: str | None = None) -> "FileBook":
        """The book with `record` added, and `key` remembered as the one that made it."""
        room = self.rooms.get(record.room) or RoomFiles()
        new = not self.holds(record.room, record.sha256)
        usage = room.usage + (record.size if new else 0)
        found = RoomFiles((*room.seqs, record.seq), usage)
        held = self.held.with_item((record.room, record.sha256), record.seq) if new else self.held
        return replace(
            self,
            records=self.records.with_item(record.seq, record),
            rooms=self.rooms.with_item(record.room, found),
            held=held,
            names=self.names.with_item((record.room, record.sha256, record.name), record.seq),
            sizes=self.sizes.with_item(record.sha256, record.size),
            keys=self.keys if key is None else self.keys.with_item(key, record),
        )

    def holds(self, room: str, sha256: str) -> bool:
        """Whether `room` has a record of the bytes `sha256`, under any name."""
        return self.held.get((room, sha256)) is not None

    def record(self, seq: int) -> FileRecord | None:
        return self.records.get(seq)

    def in_room(self, room: str) -> list[FileRecord]:
        """The records of `room`, newest first."""
        found = self.rooms.get(room) or RoomFiles()
        return [each for seq in reversed(found.seqs) if (each := self.records.get(seq))]

    def usage(self, room: str) -> int:
        """The bytes `room` holds, each distinct file counted once."""
        return (self.rooms.get(room) or RoomFiles()).usage

    def named(self, sha256: str) -> bool:
        """Whether some record names the stored file `sha256`."""
        return self.sizes.get(sha256) is not None

    def find(self, room: str, sha256: str, name: str) -> FileRecord | None:
        """The record of `room` with exactly these bytes and this name, if there's one."""
        seq = self.names.get((room, sha256, name))
        return None if seq is None else self.records.get(seq)
