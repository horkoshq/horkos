"""Properties of upcasting, with the fake chain of ask.created from version 1 to 3: step by step
equals all at once, and replay over mixed versions equals replay over the latest."""

from hypothesis import given
from hypothesis import strategies as st

from horkos.ledger import NewEvent, Payload, StoredEvent, fold, upcast_event
from tests.ledger.properties.strategies import ACTORS, STREAMS, leaves, new_ledger
from tests.ledger.upcasting_fakes import FAKE_UPCASTERS, add_tags, rename_title

v1_payloads: st.SearchStrategy[Payload] = st.fixed_dictionaries(
    {"title": st.text(max_size=10)},
    optional={
        "n": st.integers(0, 99),
        "ok": leaves,
        "tags": st.lists(st.text(max_size=3), max_size=2),
    },
)
STEPS = (rename_title, add_tags)


def at_version(payload: Payload, version: int) -> Payload:
    """A version 1 payload as a writer of `version` would have recorded it."""
    for step in STEPS[: version - 1]:
        payload = step(payload)
    return payload


def stored(version: int, payload: Payload) -> StoredEvent:
    return StoredEvent(1, 1, "room:R-1", "ask.created", version, "dana", payload)


@given(v1_payloads, st.integers(1, 3))
def test_step_by_step_equals_all_at_once(payload: Payload, start: int) -> None:
    recorded = at_version(payload, start)
    at_once = upcast_event(stored(start, recorded), FAKE_UPCASTERS)
    one_step = stored(start, recorded)
    while one_step.version < 3:
        step = FAKE_UPCASTERS.steps("ask.created", one_step.version)[0]
        one_step = stored(step.to_version, step.apply(one_step.payload))
    assert at_once.payload == one_step.payload == at_version(payload, 3)
    assert (at_once.version, at_once.recorded_version) == (3, start)


@given(
    st.lists(
        st.tuples(
            v1_payloads, st.integers(1, 3), st.sampled_from(STREAMS), st.sampled_from(ACTORS)
        ),
        min_size=1,
        max_size=12,
    )
)
def test_replay_over_mixed_versions_equals_replay_over_the_latest(
    written: list[tuple[Payload, int, str, str]],
) -> None:
    def state(
        store_events: list[tuple[str, str, int]], event: StoredEvent
    ) -> list[tuple[str, str, int]]:
        return [*store_events, (event.stream, repr(sorted(event.payload.items())), event.version)]

    with new_ledger() as mixed, new_ledger() as latest:
        for payload, version, stream, actor in written:
            mixed.append(
                NewEvent(
                    stream, "ask.created", actor, at_version(payload, version), version=version
                )
            )
            latest.append(NewEvent(stream, "ask.created", actor, at_version(payload, 3), version=3))
        nothing: list[tuple[str, str, int]] = []
        assert fold(mixed, nothing, state, upcasters=FAKE_UPCASTERS) == fold(
            latest, nothing, state, upcasters=FAKE_UPCASTERS
        )
