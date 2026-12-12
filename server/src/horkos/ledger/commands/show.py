"""horkos ledger show <seq>: one event in full, with its payload pretty-printed."""

import json
from typing import Annotated

import typer

from horkos.ledger import iso_time
from horkos.ledger.commands.filters import local_time
from horkos.ledger.commands.location import ConfigOption, LedgerOption, open_ledger
from horkos.ledger.commands.rows import event_data
from horkos.output import Console, clean

SeqArgument = Annotated[int, typer.Argument(min=1, help="The event's seq, as list shows it.")]


def show_command(
    out: Console, seq: SeqArgument, ledger: LedgerOption = None, config: ConfigOption = None
) -> None:
    with open_ledger(out, ledger, config) as reader:
        event = reader.get(seq)
        if event is None:
            out.fail(
                f"There's no event {seq} in {reader.path}.",
                "run horkos ledger list to see the events and their seqs.",
            )
        if out.json_mode:
            out.json({"ledger": str(reader.path), "event": event_data(event)})
            return
        out.facts(
            [
                ["Seq", str(event.seq)],
                ["Time", f"{local_time(event.time)}  ({iso_time(event.time)})"],
                ["Stream", event.stream],
                ["Type", event.type],
                ["Version", str(event.version)],
                ["Actor", event.actor],
                ["Key", event.key or "none"],
            ]
        )
        out.heading("Payload")
        for line in json.dumps(event.payload, indent=2, ensure_ascii=False).splitlines():
            out.emit(clean(line))
