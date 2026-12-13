"""Run the ledger commands in a folder of their own, beside a horkos.yaml whose paths.state
holds a small ledger, with no HORKOS_ variable from outside but the test's own state root."""

import os
from pathlib import Path

import pytest

from horkos.ledger import LedgerStore
from tests.config.loader.files import MINIMAL, write
from tests.ledger.helpers import FakeClock, event

STATE = "état"
"""The state folder horkos.yaml names: relative, so it's read from the folder holding it."""


@pytest.fixture(autouse=True)
def in_tmp_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in list(os.environ):
        # HORKOS_STATE_HOME stays: tests/conftest.py points it at the test's own state root.
        if name.upper().startswith("HORKOS_") and name.upper() != "HORKOS_STATE_HOME":
            monkeypatch.delenv(name)
    monkeypatch.setenv("COLUMNS", "120")
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    """horkos.yaml with paths.state set, and a ledger there with seven events."""
    write(
        tmp_path,
        MINIMAL.replace(
            "  checkout: ~/code/acme\n", f"  checkout: ~/code/acme\n  state: {STATE}\n"
        ),
    )
    (tmp_path / STATE).mkdir()
    path = tmp_path / STATE / "ledger.db"
    with LedgerStore.create(path, clock=FakeClock()) as store:
        store.append(event(1, key="ask-1", title="Café"))
        store.append_many([event(n, stream="unit:U-7", type_="unit.queued") for n in range(2, 5)])
        store.append_many([event(n, actor="reviewer", type_="review.verdict") for n in range(5, 8)])
    return path
