"""horkos files check: every recorded file checked against the store, read-only, and what it found.

It rebuilds the file book from the ledger read-only (horkos.threads.where.read_books) and checks
the store in the ledger's own state folder (horkos.files.check.check_store), with the server
running or not. It never opens FileStore, whose open clears incoming/, never writes to the state
folder, and never logs a name: names are shown on the screen only, made safe.

- Problems, each shown with every record id that names the file, its rooms and its names: a
  missing file, whose downloads answer 404 and which backups leave out, and a damaged one, whose
  bytes no longer hash to its name or whose size differs. A restore takes missing files from the
  backup, so the fix points there.
- Notes, never problems: stored files no record names, which the server removes at its next
  start, and parts in incoming/, uploads in progress or leftovers its next start clears.

--quick checks presence and size only, reading no bytes: fast on a large store, but a file of the
right size whose bytes changed passes it. Without it, every recorded file is hashed once. The
summary says which ran. The exit codes are horkos ledger check's: 0 when nothing is missing or
damaged, notes or not, and 1 when anything is.
"""

from typing import Annotated

import typer

from horkos.files.check import Problem, StoreCheck, check_store
from horkos.files.describe import size_words
from horkos.ledger.commands.location import ConfigOption, LedgerOption
from horkos.output import Console, ExitCode, Item, JsonValue, ToneName, tone_item
from horkos.threads.printing import shown
from horkos.threads.where import read_books

QuickOption = Annotated[bool, typer.Option("--quick", help="Check each file's presence and size "
                        "only, reading no bytes: fast, but a changed file of the right size "
                        "passes.")]  # fmt: skip
WHY = {"missing": "missing from files/sha256/.",
       "damaged": "damaged: its bytes or its size no longer match its record."}  # fmt: skip
FIX = "restore a backup that holds them, with horkos restore; horkos backup show lists what a " \
      "backup holds."  # fmt: skip


def _ids(problem: Problem) -> str:
    ids = list(problem.files)
    return ids[0] if len(ids) == 1 else f"{', '.join(ids[:-1])} and {ids[-1]}"


def _problem_item(problem: Problem, why: str) -> Item:
    item = tone_item(ToneName.DANGER, why, title=f"{_ids(problem)} ({', '.join(problem.rooms)}): "
                     f"{WHY[why]}")  # fmt: skip
    names = ", ".join(shown(name) for name in problem.names)
    return Item(item.tone, item.cells, item.title, (f"named {names}",))


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _notes(check: StoreCheck) -> list[Item]:
    notes: list[Item] = []
    if count := check.unrecorded:
        size = size_words(check.unrecorded_bytes)
        notes.append(tone_item(ToneName.NEUTRAL, "note", title=f"{_plural(count, 'stored file')} "
                     f"no record names, {size}: the bytes of refused or unfinished uploads. The "
                     "server removes them at its next start."))  # fmt: skip
    if count := check.in_progress:
        notes.append(tone_item(ToneName.NEUTRAL, "note", title=f"{_plural(count, 'part')} in "
                     "files/incoming/: uploads in progress while the server runs; stopped, "
                     "leftovers its next start clears."))  # fmt: skip
    return notes


def _json(check: StoreCheck) -> dict[str, JsonValue]:
    def entries(found: list[Problem]) -> list[JsonValue]:
        return [{"sha256": each.sha256, "files": list(each.files)} for each in found]

    return {"command": "horkos files check", "ok": not check.problems,
            "mode": "quick" if check.quick else "full", "recorded": check.recorded,
            "bytes": check.bytes, "missing": entries(check.missing),
            "damaged": entries(check.damaged),
            "unrecorded": {"count": check.unrecorded, "bytes": check.unrecorded_bytes},
            "in_progress": check.in_progress}  # fmt: skip


def check_command(out: Console, quick: QuickOption = False, ledger: LedgerOption = None,
                  config: ConfigOption = None) -> None:  # fmt: skip
    """Check every file the ledger records against the store, read-only, with the server running
    or not: missing and damaged files are problems (exit 1); stored files no record names and
    uploads in progress are notes.

    Example: horkos files check, or horkos files check --quick on a large store."""
    books = read_books(out, ledger, config)
    check = check_store(books.ledger.parent, books.files, quick)
    if out.json_mode:
        out.json(_json(check))
    else:
        out.items([_problem_item(each, why) for why in WHY
                   for each in getattr(check, why)] + _notes(check))  # fmt: skip
        how = "presence and size only (--quick)" if quick else "every byte hashed"
        if not check.problems:
            out.summary(f"Checked {_plural(check.recorded, 'recorded file')} "
                        f"({size_words(check.bytes)}), {how}: all whole.")  # fmt: skip
        else:
            verb = "has" if check.problems == 1 else "have"
            out.error(f"{check.problems} of {check.recorded} recorded files {verb} problems, "
                      f"{how}.", FIX)  # fmt: skip
    if check.problems:
        raise typer.Exit(ExitCode.FAILED)
