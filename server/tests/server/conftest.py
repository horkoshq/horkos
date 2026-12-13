"""Fixtures for the server tests: the server's logs, captured, with the loggers put back after."""

import io
import json
import logging
from collections.abc import Iterator

import pytest

from horkos.server.logs import LOGGERS, configure_logging
from tests.server.kit import OPENED


class Logs:
    """What the server logged, as text, and as one parsed JSON object per line."""

    def __init__(self, stream: io.StringIO) -> None:
        self.stream = stream

    @property
    def text(self) -> str:
        return self.stream.getvalue()

    def lines(self) -> list[dict[str, object]]:
        return [json.loads(line) for line in self.text.splitlines() if line.startswith("{")]


@pytest.fixture(autouse=True)
def close_ledgers() -> Iterator[None]:
    """Close every ledger a test opened through the kit and left open."""
    yield
    while OPENED:
        ledger = OPENED.pop()
        if not ledger.closed:
            ledger.close()


@pytest.fixture
def logs() -> Iterator[Logs]:
    saved = {
        name: (logger.handlers[:], logger.level, logger.propagate)
        for name in LOGGERS
        for logger in [logging.getLogger(name)]
    }
    aiohttp_access = logging.getLogger("aiohttp.access")
    disabled = aiohttp_access.disabled
    stream = io.StringIO()
    configure_logging("debug", "json", stream)
    yield Logs(stream)
    aiohttp_access.disabled = disabled
    for name, (handlers, level, propagate) in saved.items():
        logger = logging.getLogger(name)
        logger.handlers, logger.level, logger.propagate = handlers, level, propagate
