"""Fixtures for the server tests: every ledger a test opened is closed after it."""

from collections.abc import Iterator

import pytest

from tests.server.kit import OPENED


@pytest.fixture(autouse=True)
def close_ledgers() -> Iterator[None]:
    """Close every ledger a test opened through the kit and left open."""
    yield
    while OPENED:
        ledger = OPENED.pop()
        if not ledger.closed:
            ledger.close()
