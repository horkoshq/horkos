"""What the property tests generate: events, and runs of appends a writer might make, with
retries of the same keyed event and numbered ids. And the helpers that run them."""

import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from hypothesis import strategies as st

from horkos.ledger import JsonData, LedgerStore, NewEvent, StoredEvent, fold
from horkos.ledger.events import encode
from tests.ledger.helpers import FakeClock

STREAMS = ("room:R-1", "unit:U-1", "unit:U-2")
TYPES = ("ask.created", "ask.closed", "unit.queued", "review.verdict")
ACTORS = ("dana", "reviewer", "planner")

leaves = st.none() | st.booleans() | st.integers(-(2**53), 2**53) | st.text(max_size=8)
payloads: st.SearchStrategy[dict[str, JsonData]] = st.dictionaries(
    st.sampled_from(["title", "n", "tags", "ok", "é"]),
    leaves | st.lists(leaves, max_size=3),
    max_size=4,
)


@st.composite
def events(draw: st.DrawFn, key: str | None = None) -> NewEvent:
    """One event, with `key` if given."""
    return NewEvent(
        draw(st.sampled_from(STREAMS)),
        draw(st.sampled_from(TYPES)),
        draw(st.sampled_from(ACTORS)),
        draw(payloads),
        key=key,
    )


@dataclass(frozen=True)
class Append:
    event: NewEvent


@dataclass(frozen=True)
class AppendMany:
    batch: tuple[NewEvent, ...]


@dataclass(frozen=True)
class Retry:
    """Append again the keyed event that op `index` appended, modulo the keyed ones so far."""

    index: int


@dataclass(frozen=True)
class Numbered:
    """append_numbered, in sequence ask."""

    event: NewEvent


type Op = Append | AppendMany | Retry | Numbered


@st.composite
def runs(draw: st.DrawFn, max_ops: int = 12) -> list[Op]:
    """A run of appends: single, batched, numbered, with every key used once, and retries."""
    count = draw(st.integers(1, max_ops))
    ops: list[Op] = []
    keys = 0

    def keyed() -> str | None:
        nonlocal keys
        if not draw(st.booleans()):
            return None
        keys += 1
        return f"key-{keys}"

    for _ in range(count):
        kind = draw(st.sampled_from(["one", "many", "retry", "numbered"]))
        if kind == "one":
            ops.append(Append(draw(events(keyed()))))
        elif kind == "many":
            size = draw(st.integers(1, 4))
            ops.append(AppendMany(tuple(draw(events(keyed())) for _ in range(size))))
        elif kind == "retry":
            ops.append(Retry(draw(st.integers(0, 20))))
        else:
            ops.append(Numbered(draw(events(keyed()))))
    return ops


def run(store: LedgerStore, ops: list[Op]) -> list[tuple[StoredEvent, int | None]]:
    """Run `ops` on `store`. Returns each event appended or found again, with its number."""
    done: list[tuple[StoredEvent, int | None]] = []
    keyed: list[tuple[NewEvent, bool]] = []
    for op in ops:
        if isinstance(op, Append):
            done.append((store.append(op.event), None))
            keyed += [(op.event, False)] if op.event.key else []
        elif isinstance(op, AppendMany):
            done += [(each, None) for each in store.append_many(list(op.batch))]
            keyed += [(each, False) for each in op.batch if each.key]
        elif isinstance(op, Numbered):
            with store.transaction() as work:
                done.append(work.append_numbered("ask", op.event))
            keyed += [(op.event, True)] if op.event.key else []
        elif keyed:
            event, numbered = keyed[op.index % len(keyed)]
            if numbered:
                with store.transaction() as work:
                    done.append(work.append_numbered("ask", event))
            else:
                done.append((store.append(event), None))
    return done


type Row = tuple[int, str, str, int, str, str, str | None]


def as_row(event: StoredEvent) -> Row:
    """An event as replay sees it, its time left out, the payload as canonical text."""
    return (
        event.seq,
        event.stream,
        event.type,
        event.version,
        event.actor,
        encode(event.payload),
        event.key,
    )


def replayed(source: LedgerStore) -> list[Row]:
    """The state replay rebuilds: every event, in order."""
    nothing: list[Row] = []
    return fold(source, nothing, lambda state, event: [*state, as_row(event)])


@contextmanager
def new_ledger() -> Generator[LedgerStore]:
    """A new ledger in a folder of its own, removed afterwards: one per example."""
    with (
        tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder,
        LedgerStore.create(Path(folder) / "ledger.db", clock=FakeClock()) as store,
    ):
        yield store
