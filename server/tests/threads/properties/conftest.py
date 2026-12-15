"""The thread properties run thousands of small transactions, each on a new ledger. They test what
is stored and rebuilt, not what survives a power cut, so their writers don't sync to disk, as in
tests/ledger/properties/: that takes a run from minutes to seconds."""

from collections.abc import Iterator

import pytest

from horkos.ledger.connect import WRITER_PRAGMAS


@pytest.fixture(scope="module", autouse=True)
def no_sync() -> Iterator[None]:
    # First, so the switch to WAL mode doesn't sync either.
    others = tuple(pragma for pragma in WRITER_PRAGMAS if "synchronous" not in pragma)
    pragmas = ("PRAGMA synchronous = OFF", *others)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("horkos.ledger.connect.WRITER_PRAGMAS", pragmas)
        yield
