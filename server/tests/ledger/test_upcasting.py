"""Upcasting: the checks on a registry, the latest version of a type, an event upcast step by
step with the version on disk kept, a version too new refused, and replay and export with it;
and the first step Horkos ships, message.posted 1 to 2."""

import io
import json
from pathlib import Path

import pytest

from horkos.ledger import (
    UPCASTERS,
    LedgerError,
    LedgerStore,
    NewEvent,
    Payload,
    StoredEvent,
    Upcaster,
    Upcasters,
    export_jsonl,
    fold,
    iter_events,
    upcast,
    upcast_event,
)
from horkos.ledger.upcasters import SHIPPED
from tests.ledger.upcasting_fakes import FAKE_UPCASTERS, V1, V2, V3, add_tags, rename_title

POSTED_V1 = (
    '{"room":"R-2","text":"The retry path needs a test.","thread":"checkout-api","via":"token"}'
)
"""A message.posted payload of version 1, as P1.3-2 (#49) recorded it: its stored JSON text."""


def stored(version: int, payload: Payload, seq: int = 7) -> StoredEvent:
    return StoredEvent(seq, 1, "room:R-1", "ask.created", version, "dana", payload)


def test_the_shipped_upcasters_pass_their_checks() -> None:
    assert Upcasters(UPCASTERS).latest_version("ask.created") == SHIPPED.latest_version(
        "ask.created"
    )
    assert SHIPPED.latest_version("ask.created") == 1 + len(SHIPPED.steps("ask.created", 1))


def test_latest_version() -> None:
    assert FAKE_UPCASTERS.latest_version("ask.created") == 3
    assert FAKE_UPCASTERS.latest_version("unit.queued") == 1
    assert [step.to_version for step in FAKE_UPCASTERS.steps("ask.created", 1)] == [2, 3]
    assert FAKE_UPCASTERS.steps("ask.created", 3) == ()


def test_an_event_is_upcast_step_by_step_keeping_the_version_on_disk() -> None:
    event = stored(1, V1)
    assert event.recorded_version == 1
    latest = upcast_event(event, FAKE_UPCASTERS)
    assert (latest.version, latest.recorded_version, latest.payload) == (3, 1, V3)
    assert (latest.seq, latest.type, latest.actor) == (7, "ask.created", "dana")
    assert event.payload == V1  # The event read from disk is unchanged.
    from_2 = upcast_event(stored(2, V2), FAKE_UPCASTERS)
    assert (from_2.version, from_2.recorded_version, from_2.payload) == (3, 2, V3)


def test_an_event_at_the_latest_version_comes_back_as_it_is() -> None:
    event = stored(3, V3)
    assert upcast_event(event, FAKE_UPCASTERS) is event
    first = stored(1, V1)
    assert upcast(first) is first  # Horkos ships no upcaster of ask.created yet.


def test_a_version_newer_than_this_horkos_knows_is_refused() -> None:
    with pytest.raises(LedgerError) as caught:
        upcast_event(stored(4, V3, seq=42), FAKE_UPCASTERS)
    assert caught.value.what == (
        "Event 42 is ask.created version 4, and this Horkos knows it only up to version 3."
    )
    assert caught.value.fix == "update Horkos: a newer one wrote this event."


@pytest.mark.parametrize(
    ("steps", "message"),
    [
        ((Upcaster("ask.created", 2, "Add tags", add_tags),), r"start from versions \[2\]"),
        (
            (
                Upcaster("ask.created", 1, "Rename title", rename_title),
                Upcaster("ask.created", 1, "Rename it again", rename_title),
            ),
            r"start from versions \[1, 1\], but they must start from \[1, 2\]",
        ),
        (
            (
                Upcaster("ask.created", 1, "Rename title", rename_title),
                Upcaster("ask.created", 3, "Add tags", add_tags),
            ),
            r"\[1, 3\]",
        ),
        ((Upcaster("Ask", 1, "Rename title", rename_title),), "isn't a dotted lowercase name"),
        ((Upcaster("ask.created", 0, "Rename title", rename_title),), "starts from 0"),
        ((Upcaster("ask.created", True, "Rename", rename_title),), "starts from True"),
        ((Upcaster("ask.created", 1, "Rename title.", rename_title),), "one-line description"),
        ((Upcaster("ask.created", 1, "Rename\ntitle", rename_title),), "one-line description"),
        ((Upcaster("ask.created", 1, " ", rename_title),), "one-line description"),
    ],
)
def test_a_registry_is_checked_when_built(steps: tuple[Upcaster, ...], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        Upcasters(steps)


def test_replay_and_fold_upcast_each_event(store: LedgerStore) -> None:
    store.append(NewEvent("room:R-1", "ask.created", "dana", V1, version=1))
    store.append(NewEvent("room:R-1", "ask.created", "dana", V2, version=2))
    store.append(NewEvent("room:R-1", "unit.queued", "dana", {"unit": "U-7"}))
    events = list(iter_events(store, upcasters=FAKE_UPCASTERS))
    assert [(e.version, e.recorded_version) for e in events] == [(3, 1), (3, 2), (1, 1)]
    assert [e.payload for e in events[:2]] == [V3, V3]
    nothing: list[Payload] = []
    payloads = fold(store, nothing, lambda seen, e: [*seen, e.payload], upcasters=FAKE_UPCASTERS)
    assert payloads[:2] == [V3, V3]
    with pytest.raises(LedgerError, match=r"ask\.created version 2"):
        list(iter_events(store))  # Horkos itself knows only version 1 of ask.created.


def test_export_as_recorded_and_upcast(store: LedgerStore, ledger_file: Path) -> None:
    store.append(NewEvent("room:R-1", "ask.created", "dana", V1))
    recorded, current = io.BytesIO(), io.BytesIO()
    export_jsonl(store.reader, recorded)
    export_jsonl(store.reader, current, upcasters=FAKE_UPCASTERS)
    as_recorded = json.loads(recorded.getvalue())
    as_current = json.loads(current.getvalue())
    assert (as_recorded["version"], as_recorded["payload"]) == (1, V1)
    assert "recorded_version" not in as_recorded
    assert list(as_current) == [
        "seq",
        "time",
        "stream",
        "type",
        "version",
        "recorded_version",
        "actor",
        "key",
        "payload",
    ]
    assert (as_current["version"], as_current["recorded_version"]) == (3, 1)
    assert (
        current.getvalue().decode().endswith('"payload":{"n":1,"name":"Acme launch","tags":[]}}\n')
    )


def test_a_version_1_message_reads_with_no_files() -> None:
    """Every message posted before attachments must still read, in the shape readers expect."""
    old = StoredEvent(1042, 1, "messages:R-2/checkout-api", "message.posted", 1, "dana",
                      json.loads(POSTED_V1))  # fmt: skip
    latest = upcast(old)
    assert (latest.version, latest.recorded_version) == (2, 1)
    assert latest.payload == {"room": "R-2", "thread": "checkout-api",
                              "text": "The retry path needs a test.", "files": [],
                              "via": "token"}  # fmt: skip


def test_the_shipped_step_of_message_posted_is_pure() -> None:
    """A step that changed what it's given would change the event replay holds, not a copy."""
    assert SHIPPED.latest_version("message.posted") == 2
    (step,) = SHIPPED.steps("message.posted", 1)
    given = json.loads(POSTED_V1)
    step.apply(given)
    assert given == json.loads(POSTED_V1)
