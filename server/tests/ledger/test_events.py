"""events.py: what a NewEvent accepts, and the one way a payload is encoded."""

import dataclasses
import math
from typing import Any

import pytest

from horkos.ledger import LedgerError, NewEvent, StoredEvent, iso_time
from horkos.ledger.events import MAX_NAME, MAX_PAYLOAD, encode_payload, from_row


def new(**fields: Any) -> NewEvent:
    values: dict[str, Any] = {
        "stream": "room:R-1",
        "type": "ask.created",
        "actor": "dana",
        "payload": {},
    }
    return NewEvent(**(values | fields))


def test_a_valid_event() -> None:
    made = new(payload={"title": "Acme", "n": 1}, version=2, key="ask-1")
    assert made.encoded == '{"n":1,"title":"Acme"}'
    assert made.version == 2
    with pytest.raises(dataclasses.FrozenInstanceError):
        made.actor = "mallory"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"stream": ""}, "stream must have 1 to"),
        ({"actor": "d" * (MAX_NAME + 1)}, "actor must have 1 to"),
        ({"stream": "room R-1"}, "whitespace or a control character"),
        ({"actor": "dana\x1b[31m"}, "whitespace or a control character"),
        ({"key": "k\n1"}, "whitespace or a control character"),
        ({"type": "AskCreated"}, "isn't a dotted lowercase name"),
        ({"type": "ask"}, "isn't a dotted lowercase name"),
        ({"type": "ask."}, "isn't a dotted lowercase name"),
        ({"version": 0}, "whole number from 1"),
        ({"version": True}, "whole number from 1"),
        ({"version": "1"}, "whole number from 1"),
        ({"payload": []}, "must be a dict"),
        ({"payload": {"at": math.nan}}, "JSON can't represent"),
        ({"payload": {"at": math.inf}}, "JSON can't represent"),
        ({"payload": {1: "one"}}, "key that isn't a string"),
        ({"payload": {"pair": (1, 2)}}, "a tuple, which isn't plain JSON"),
        ({"payload": {"tags": {"a"}}}, "a set, which isn't plain JSON"),
        ({"payload": {"bad": "\ud800"}}, "isn't valid Unicode"),
    ],
)
def test_a_bad_event_is_refused(fields: dict[str, Any], message: str) -> None:
    with pytest.raises(LedgerError, match=message):
        new(**fields)


def test_a_payload_nested_too_deep() -> None:
    payload: dict[str, Any] = {}
    inner = payload
    for _ in range(101):
        inner["a"] = inner = {}
    with pytest.raises(LedgerError, match="nested more than 100 levels"):
        new(payload=payload)


def test_a_payload_at_most_one_mebibyte() -> None:
    room = MAX_PAYLOAD - len('{"text":""}')
    assert len(new(payload={"text": "a" * room}).encoded) == MAX_PAYLOAD
    with pytest.raises(LedgerError, match=f"takes {MAX_PAYLOAD + 1} bytes"):
        new(payload={"text": "é" * (room // 2 + 1)})


def test_equal_payloads_encode_the_same() -> None:
    first = encode_payload({"b": [1, 2.5, None, True], "a": {"z": "é", "y": "日本"}})
    second = encode_payload({"a": {"y": "日本", "z": "é"}, "b": [1, 2.5, None, True]})
    assert first == second == '{"a":{"y":"日本","z":"é"},"b":[1,2.5,null,true]}'


def test_iso_time_keeps_every_microsecond() -> None:
    assert iso_time(0) == "1970-01-01T00:00:00.000000Z"
    assert iso_time(1_796_893_200_123_456) == "2026-12-10T09:00:00.123456Z"


def test_a_row_and_its_data() -> None:
    stored = from_row((7, 1_000_001, "unit:U-1", "unit.queued", 1, "horkos", '{"a":1}', None))
    assert stored == StoredEvent(7, 1_000_001, "unit:U-1", "unit.queued", 1, "horkos", {"a": 1})
    assert stored.to_data() == {
        "seq": 7,
        "time": "1970-01-01T00:00:01.000001Z",
        "stream": "unit:U-1",
        "type": "unit.queued",
        "version": 1,
        "actor": "horkos",
        "key": None,
        "payload": {"a": 1},
    }
