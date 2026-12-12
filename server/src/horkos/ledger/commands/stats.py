"""horkos ledger stats: how many events, from when to when, the file, and the top types."""

from horkos.ledger import TypeCount, iso_time
from horkos.ledger.commands.filters import local_time
from horkos.ledger.commands.location import ConfigOption, LedgerOption, open_ledger
from horkos.output import Console, JsonValue

TOP_TYPES = 10
UNITS = ("bytes", "KiB", "MiB", "GiB", "TiB")


def file_size(size: int) -> str:
    """A size in bytes as people read it: 812 bytes, 48.0 KiB, 1.2 MiB."""
    amount, unit = float(size), 0
    while amount >= 1024 and unit < len(UNITS) - 1:
        amount, unit = amount / 1024, unit + 1
    return f"{size} bytes" if unit == 0 else f"{amount:.1f} {UNITS[unit]}"


def _type_data(each: TypeCount) -> dict[str, JsonValue]:
    first, last = iso_time(each.first_time), iso_time(each.last_time)
    return {"type": each.type, "count": each.count, "first_time": first, "last_time": last}


def stats_command(out: Console, ledger: LedgerOption = None, config: ConfigOption = None) -> None:
    with open_ledger(out, ledger, config) as reader:
        stats = reader.stats()
    first, last = stats.first_time, stats.last_time
    if out.json_mode:
        out.json(
            {
                "ledger": str(reader.path),
                "count": stats.count,
                "first_time": iso_time(first) if first is not None else None,
                "last_time": iso_time(last) if last is not None else None,
                "types": [_type_data(each) for each in stats.types],
                "file_size": stats.file_size,
                "user_version": stats.user_version,
                "sqlite_version": stats.sqlite_version,
            }
        )
        return
    out.facts(
        [
            ["Ledger", str(reader.path)],
            ["Events", str(stats.count)],
            ["First", local_time(first) if first is not None else "none yet"],
            ["Last", local_time(last) if last is not None else "none yet"],
            ["Size", file_size(stats.file_size)],
            ["Schema", f"version {stats.user_version}"],
            ["SQLite", stats.sqlite_version],
        ]
    )
    if not stats.types:
        return
    out.heading(f"Top types, of {len(stats.types)}")
    out.facts(
        [
            [each.type, str(each.count), f"last {local_time(each.last_time)}"]
            for each in stats.types[:TOP_TYPES]
        ]
    )
