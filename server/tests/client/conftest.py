"""Fixtures for these tests: every ledger a live room opened is closed after the test."""

from tests.server.conftest import close_ledgers

__all__ = ["close_ledgers"]
