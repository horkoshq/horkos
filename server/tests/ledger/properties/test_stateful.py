"""A stateful test of the store: Hypothesis runs appends, batches, retries of keyed events,
numbers, reopenings and a migration (fake versions 2 and 3) in any order, and after every step
checks that replay, the stats and the full check agree with a model kept in memory."""

import shutil
import sqlite3
import tempfile
from pathlib import Path

import pytest
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from horkos.ledger import LedgerStore, NewEvent, full_check
from tests.ledger.helpers import FakeClock
from tests.ledger.migrations.fakes import FAKE_MIGRATIONS, use_fake_versions
from tests.ledger.properties.strategies import Row, events, replayed

type Model = tuple[str, str, int, str, str, str | None]


def modelled(event: NewEvent) -> Model:
    return (event.stream, event.type, event.version, event.actor, event.encoded, event.key)


class LedgerMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.folder = Path(tempfile.mkdtemp())
        self.path = self.folder / "ledger.db"
        self.clock = FakeClock()
        self.versions = pytest.MonkeyPatch()
        self.store = LedgerStore.create(self.path, clock=self.clock)
        self.model: list[Model] = []
        self.keyed: dict[str, NewEvent] = {}
        self.numbers: dict[str, int] = {}
        self.migrated = False

    def _key(self, data: st.DataObject) -> str | None:
        return f"key-{len(self.keyed) + 1}" if data.draw(st.booleans(), "keyed") else None

    def _appended(self, event: NewEvent) -> None:
        self.model.append(modelled(event))
        if event.key is not None:
            self.keyed[event.key] = event

    @rule(data=st.data())
    def append(self, data: st.DataObject) -> None:
        event = data.draw(events(self._key(data)), "event")
        assert self.store.append(event).seq == len(self.model) + 1
        self._appended(event)

    @rule(data=st.data(), size=st.integers(1, 4))
    def append_many(self, data: st.DataObject, size: int) -> None:
        batch: list[NewEvent] = []
        for _ in range(size):
            event = data.draw(events(self._key(data)), "event")
            batch.append(event)
            if event.key is not None:
                self.keyed[event.key] = event  # The next key in the batch is a new one.
        stored = self.store.append_many(batch)
        assert [each.seq for each in stored] == list(
            range(len(self.model) + 1, len(self.model) + size + 1)
        )
        self.model += [modelled(event) for event in batch]

    @precondition(lambda self: bool(self.keyed))
    @rule(data=st.data())
    def retry(self, data: st.DataObject) -> None:
        key = data.draw(st.sampled_from(sorted(self.keyed)), "key")
        seq = next(n for n, each in enumerate(self.model, 1) if each[5] == key)
        assert self.store.append(self.keyed[key]).seq == seq

    @rule(name=st.sampled_from(["ask", "unit"]))
    def next_number(self, name: str) -> None:
        self.numbers[name] = self.numbers.get(name, 0) + 1
        assert self.store.next_number(name) == self.numbers[name]

    @rule()
    def reopen(self) -> None:
        self.store.close()
        self.store = LedgerStore.open(self.path, clock=self.clock)

    @precondition(lambda self: not self.migrated)
    @rule()
    def migrate(self) -> None:
        self.store.close()
        use_fake_versions(self.versions)
        self.store = LedgerStore.open(self.path, migrate="auto", clock=self.clock)
        assert self.store.migrated is not None
        assert self.store.migrated.steps == FAKE_MIGRATIONS
        self.migrated = True

    @invariant()
    def agrees_with_the_model(self) -> None:
        expected: list[Row] = [
            (seq, stream, type_, version, actor, payload, key)
            for seq, (stream, type_, version, actor, payload, key) in enumerate(self.model, 1)
        ]
        assert replayed(self.store) == expected
        stats = self.store.stats()
        assert stats.count == len(self.model)
        assert {each.type: each.count for each in stats.types} == {
            type_: sum(1 for each in self.model if each[1] == type_)
            for type_ in {m[1] for m in self.model}
        }
        assert stats.user_version == (3 if self.migrated else 1)
        assert full_check(self.path) == []
        assert self._sequences() == self.numbers

    def _sequences(self) -> dict[str, int]:
        connection = sqlite3.connect(f"{self.path.absolute().as_uri()}?mode=ro", uri=True)
        try:
            rows: list[tuple[str, int]] = connection.execute(
                "SELECT name, last FROM sequences"
            ).fetchall()
            return dict(rows)
        finally:
            connection.close()

    def teardown(self) -> None:
        self.store.close()
        self.versions.undo()
        shutil.rmtree(self.folder, ignore_errors=True)


TestLedgerMachine = LedgerMachine.TestCase
