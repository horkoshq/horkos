"""horkos config schema: print the JSON Schema of horkos.yaml, or write it, or the reference."""

from pathlib import Path
from typing import Annotated

import typer

from horkos.config import reference_page, schema_text
from horkos.output import Console

OutputOption = Annotated[
    Path | None,
    typer.Option(
        "--output", help="Write the schema to this file instead of printing it.", show_default=False
    ),
]
ReferenceOption = Annotated[
    Path | None,
    typer.Option(
        "--reference",
        help="Write the configuration reference page's Markdown to this file instead. The docs "
        "site's page is written this way.",
        show_default=False,
    ),
]


def write_text(file: Path, text: str) -> None:
    """Write `text` as UTF-8 with LF line endings on every system, making its folder."""
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8", newline="\n")


def schema_command(
    out: Console, output: OutputOption = None, reference: ReferenceOption = None
) -> None:
    if output is None and reference is None:
        out.emit(schema_text().removesuffix("\n"))
        return
    written: list[str] = []
    if output is not None:
        write_text(output, schema_text())
        written.append(str(output))
    if reference is not None:
        write_text(reference, reference_page())
        written.append(str(reference))
    out.finish(ok=True, summary=f"Wrote {' and '.join(written)}.")
