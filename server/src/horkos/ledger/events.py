"""NewEvent, what a writer appends, and StoredEvent, what the ledger gives back.

A payload is encoded one way only: keys sorted, no spaces, UTF-8, no NaN or infinity. Equal
payloads give equal text, which the idempotency check and the export rely on.
"""

import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import cast

from horkos.ledger.errors import LedgerError

type JsonData = str | int | float | bool | Sequence[JsonData] | Mapping[str, JsonData] | None

MAX_NAME = 200
"""The most characters a stream, type, actor, key or sequence name may have."""
MAX_PAYLOAD = 1024 * 1024
"""The most bytes a payload may take once encoded."""
TYPE_PATTERN = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+")
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def check_name(what: str, value: str) -> None:
    """A name is non-empty, short, and has no whitespace or control characters."""
    if not value or len(value) > MAX_NAME:
        raise LedgerError(f"The {what} must have 1 to {MAX_NAME} characters, got {len(value)}.")
    if any(char.isspace() or not char.isprintable() for char in value):
        raise LedgerError(f"The {what} {value!r} has whitespace or a control character.")


def _check_data(value: object, depth: int = 0) -> None:
    """Plain JSON data only: no tuples, sets, bytes, non-string keys, NaN or infinity."""
    if depth > 100:
        raise LedgerError("The payload is nested more than 100 levels deep.")
    if value is None or isinstance(value, str | bool | int):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise LedgerError(f"The payload holds {value}, which JSON can't represent.")
        return
    if isinstance(value, list):
        items: list[object] = value  # pyright: ignore[reportUnknownVariableType]
        for item in items:
            _check_data(item, depth + 1)
        return
    if isinstance(value, dict):
        pairs: dict[object, object] = value  # pyright: ignore[reportUnknownVariableType]
        for key, item in pairs.items():
            if not isinstance(key, str):
                raise LedgerError(f"The payload has a key that isn't a string: {key!r}.")
            _check_data(item, depth + 1)
        return
    raise LedgerError(f"The payload holds a {type(value).__name__}, which isn't plain JSON data.")


def encode(data: Mapping[str, JsonData]) -> str:
    """The canonical JSON text of `data`: sorted keys, no spaces, non-ASCII kept as it is."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def encode_payload(payload: Mapping[str, JsonData]) -> str:
    """Check that `payload` is a JSON object of plain data, at most 1 MiB, and encode it."""
    if not isinstance(payload, dict):
        raise LedgerError(f"The payload must be a dict, got a {type(payload).__name__}.")
    _check_data(payload)
    text = encode(payload)
    try:
        size = len(text.encode("utf-8"))
    except UnicodeEncodeError as error:
        raise LedgerError("The payload holds text that isn't valid Unicode.") from error
    if size > MAX_PAYLOAD:
        raise LedgerError(
            f"The payload takes {size} bytes once encoded; the most is {MAX_PAYLOAD}."
        )
    return text


def iso_time(micros: int) -> str:
    """A time in microseconds since the epoch, as ISO 8601 in UTC: 2026-12-12T09:30:00.000000Z."""
    moment = EPOCH + timedelta(microseconds=micros)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


@dataclass(frozen=True, slots=True)
class NewEvent:
    """An event to append. Checked when it's made, so a bad one never reaches the ledger.

    `type` is a dotted lowercase name, such as ask.created. `key`, when set, makes the append
    idempotent: appending an event with a stored key returns the stored event and writes nothing.
    The payload is encoded when the event is made, and `encoded` is what the ledger stores.
    """

    stream: str
    type: str
    actor: str
    payload: Mapping[str, JsonData]
    version: int = 1
    key: str | None = None
    encoded: str = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        check_name("stream", self.stream)
        check_name("type", self.type)
        if not TYPE_PATTERN.fullmatch(self.type):
            raise LedgerError(
                f"The type {self.type!r} isn't a dotted lowercase name.",
                "name it like ask.created or unit.go_given.",
            )
        check_name("actor", self.actor)
        if self.key is not None:
            check_name("key", self.key)
        version = cast(object, self.version)  # Callers may pass anything.
        if isinstance(version, bool) or not isinstance(version, int) or version < 1:
            raise LedgerError(f"The version must be a whole number from 1, got {version!r}.")
        object.__setattr__(self, "encoded", encode_payload(self.payload))


@dataclass(frozen=True, slots=True)
class StoredEvent:
    """An event as the ledger holds it: its number in the ledger and when it was recorded.

    Replay gives each event upcast to its type's latest version: `version` and `payload` are
    then the latest, and `recorded_version` is the version stored on disk. As read, the two
    versions are equal.
    """

    seq: int
    time: int
    """Microseconds since 1970-01-01, UTC."""
    stream: str
    type: str
    version: int
    actor: str
    payload: Mapping[str, JsonData]
    key: str | None = None
    recorded_version: int = 0
    """The version stored on disk. Left out, it's `version`."""

    def __post_init__(self) -> None:
        if not self.recorded_version:
            object.__setattr__(self, "recorded_version", self.version)

    def to_data(self, *, recorded_version: bool = False) -> dict[str, JsonData]:
        """The event as plain data, with its time in ISO 8601: what export and --json print.
        With `recorded_version`, the version stored on disk follows `version`."""
        data: dict[str, JsonData] = {
            "seq": self.seq,
            "time": iso_time(self.time),
            "stream": self.stream,
            "type": self.type,
            "version": self.version,
        }
        if recorded_version:
            data["recorded_version"] = self.recorded_version
        data["actor"] = self.actor
        data["key"] = self.key
        data["payload"] = self.payload
        return data


type Row = tuple[int, int, str, str, int, str, str, str | None]


def from_row(row: Row) -> StoredEvent:
    """The event in a row of seq, time, stream, type, version, actor, payload and key."""
    seq, time, stream, type_, version, actor, payload, key = row
    return StoredEvent(seq, time, stream, type_, version, actor, json.loads(payload), key)
