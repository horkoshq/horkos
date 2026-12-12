"""--current: show events upcast to their type's latest version, instead of as recorded.

The viewing commands print events as recorded, the audit truth. With --current, show and export
print each as replay reads it, at its type's latest version, with the version on disk beside it.
An event of a version newer than this Horkos knows stops them with the error and its fix.
"""

from typing import Annotated

import typer

CurrentOption = Annotated[
    bool,
    typer.Option(
        "--current",
        help="Show each event upcast to its type's latest version, as replay reads it, with the "
        "version recorded on disk beside it. Without it, events are shown as recorded.",
    ),
]
