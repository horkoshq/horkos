"""horkos.errors: the error catalogue, one entry per code every user-facing error carries.

When something fails, the user sees what happened, the fix, and a line such as

    code: state.locked · id: 7f3a2c1b

The code is stable: it leads to its section of docs/reference/errors.md, written from this
catalogue, which says what it means, why it happens and what fixes it. The id is this one
occurrence's, the key to `horkos logs --error <id>`. Each error class carries its code as `code`,
set where it's raised or fixed by its class (StateLocked is always state.locked). An error with
no code, which only a bug raises, is internal.unexpected. Import from this package.
"""

from horkos.errors.catalogue import ENTRIES
from horkos.errors.config_codes import CONFIG_ENTRIES, config_code
from horkos.errors.entry import DOCS, REPORT, ErrorCode

UNEXPECTED = "internal.unexpected"
"""The code of an error no catalogue entry covers: an exception Horkos didn't expect."""

CATALOGUE: dict[str, ErrorCode] = {**ENTRIES, **CONFIG_ENTRIES}
"""Every code, by code."""


def lookup(code: str) -> ErrorCode:
    """The entry for `code`, or internal.unexpected's for a code the catalogue lacks."""
    return CATALOGUE.get(code) or CATALOGUE[UNEXPECTED]


def code_of(error: BaseException) -> str:
    """The catalogue code `error` carries, or internal.unexpected when it carries none."""
    code = getattr(error, "code", None)
    return code if isinstance(code, str) and code in CATALOGUE else UNEXPECTED


__all__ = [
    "CATALOGUE",
    "DOCS",
    "REPORT",
    "UNEXPECTED",
    "ErrorCode",
    "code_of",
    "config_code",
    "lookup",
]
