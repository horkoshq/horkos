"""Fixtures for the ledger tests: a ledger in a folder whose name has a space and an accent,
and a clock the test controls."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from horkos.ledger import LedgerStore
from tests.ledger.helpers import FakeClock


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def ledger_file(tmp_path: Path) -> Path:
    folder = tmp_path / "état de Dana"
    folder.mkdir()
    return folder / "ledger.db"


@pytest.fixture
def store(ledger_file: Path, clock: FakeClock) -> Iterator[LedgerStore]:
    with LedgerStore.create(ledger_file, clock=clock) as opened:
        yield opened
