"""preview(): the change between two texts of horkos.yaml, as a unified diff to show first."""

import difflib

from horkos.config.document.layout import BYTE_ORDER_MARK

CONTEXT = 3
"""Unchanged lines shown around each change."""


def preview(old: str, new: str, name: str) -> str:
    """A unified diff from `old` to `new`, both headed `name`, with three lines of context.

    Lines are compared without their line endings or a byte order mark, which a diff can't
    show. Empty when the texts hold the same lines.
    """
    lines = difflib.unified_diff(
        old.removeprefix(BYTE_ORDER_MARK).splitlines(),
        new.removeprefix(BYTE_ORDER_MARK).splitlines(),
        fromfile=f"{name} (now)",
        tofile=f"{name} (after)",
        n=CONTEXT,
        lineterm="",
    )
    return "\n".join(lines)
