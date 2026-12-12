"""The capability table in use: CAPABILITIES, unless a test swaps in its own with using_table().

Every check and resolve() reads the table through table_in_use(), so a test can prove that a
table built from other data, such as an engine with no effort levels, works through the whole
loader with no other change.
"""

from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar

from horkos.config.model_choice.capabilities import CAPABILITIES
from horkos.config.model_choice.table import Capabilities

_IN_USE: ContextVar[Capabilities] = ContextVar("capabilities", default=CAPABILITIES)


def table_in_use() -> Capabilities:
    """The capability table the checks read."""
    return _IN_USE.get()


@contextmanager
def using_table(table: Capabilities) -> Generator[Capabilities]:
    """Check and resolve against `table` inside the block, then go back to the one before."""
    token = _IN_USE.set(table)
    try:
        yield table
    finally:
        _IN_USE.reset(token)
