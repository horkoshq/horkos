"""horkos ledger export: the events as JSON Lines, to standard output or a file.

The bytes are the same for the same ledger and filters on every system: UTF-8, LF line ends.
"""

from pathlib import Path
from typing import Annotated

import typer

from horkos.ledger import export_jsonl
from horkos.ledger.commands.filters import (
    ActorOption,
    SinceOption,
    StreamOption,
    TypeOption,
    UntilOption,
    build_filter,
)
from horkos.ledger.commands.location import ConfigOption, LedgerOption, open_ledger
from horkos.output import Console

OutputOption = Annotated[
    Path | None,
    typer.Option(
        "--output",
        help="Write the JSON Lines to this file, replacing it, instead of standard output.",
        show_default=False,
    ),
]


def export_command(
    out: Console,
    output: OutputOption = None,
    stream: StreamOption = None,
    type_: TypeOption = None,
    actor: ActorOption = None,
    since: SinceOption = None,
    until: UntilOption = None,
    ledger: LedgerOption = None,
    config: ConfigOption = None,
) -> None:
    where = build_filter(out, stream, type_, actor, since, until)
    with open_ledger(out, ledger, config) as reader:
        if output is None:
            out.stdout.flush()
            export_jsonl(reader, out.stdout.buffer, where)
            out.stdout.buffer.flush()
            return
        with output.open("wb") as file:
            count = export_jsonl(reader, file, where)
    counted = f"{count} event{'' if count == 1 else 's'}"
    out.finish(
        ok=True,
        summary=f"Wrote {counted} to {output}.",
        extra={"file": str(output), "events": count},
    )
