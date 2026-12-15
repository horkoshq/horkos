"""horkos restore's preview, and the question after it.

The preview says what the backup holds, what the state folder holds now, the difference in plain
words, the files: in the backup, taken from this folder, missing from both (file_restore.py),
which files are replaced, and where the pre-restore backup goes. Losing events is the
dangerous case, and only there the person types the project's name, with the output kit's typed
confirmation; otherwise it's yes or no. --yes answers for a script, and without a terminal a
question is refused, as everywhere. With --json, the preview is the document's fields.
"""

import typer

from horkos.backups.file_restore import count_files
from horkos.backups.prepare import Prepared
from horkos.backups.preview import difference, files_words, moment
from horkos.backups.settings import backups_folder
from horkos.output import Console, ExitCode, JsonValue, ask, confirm_typed


def show(out: Console, prepared: Prepared) -> dict[str, JsonValue]:
    """Print the preview; returns it as --json gives it."""
    request, manifest = prepared.request, prepared.verified.manifest
    words, dangerous = difference(manifest.ledger, prepared.current)
    state = request.sources.state
    files = count_files(prepared.verified, state)
    preview: dict[str, JsonValue] = {
        "command": "horkos restore",
        "backup": str(request.backup),
        "events": manifest.ledger.events,
        "current_events": prepared.current.events if prepared.current else None,
        "difference": words,
        "dangerous": dangerous,
        "files_held": files.held,
        "files_filled": files.filled,
        "files_missing": files.missing,
    }
    if out.json_mode:
        return preview
    first = f"a pre-restore backup, in {backups_folder(state)}"
    out.facts(
        [
            ("Backup", f"{request.backup.name}, made {manifest.created:%Y-%m-%d %H:%M} UTC"),
            ("", moment(manifest.ledger)),
            ("Current", moment(prepared.current) if prepared.current else "no ledger"),
            ("", words),
            ("Files", files_words(files, manifest.held_files is None)),
            ("Replaces", f"ledger.db, project.json and files/ in {state}"),
            ("First", first if prepared.current else "nothing to back up: there's no ledger"),
        ]
    )
    if manifest.project.id != request.project.id:
        out.emit(
            f"Warning: this backup is of another project, {manifest.project.id}. "
            "--other-project restores it here."
        )
    return preview


class Asker:
    """The restore's Confirm: shows the preview, then asks as the module docstring says."""

    def __init__(self, out: Console, yes: bool, name: str, preview: dict[str, JsonValue]) -> None:
        self.out, self.yes, self.name, self.preview = out, yes, name, preview

    def __call__(self, prepared: Prepared) -> None:
        self.preview.update(show(self.out, prepared))
        if self.yes:
            return
        if self.preview["dangerous"] and not self.out.json_mode:
            action = "replace this ledger with the backup"
            if not confirm_typed(self.out, self.name, len(self.name), action=action):
                self.out.summary("Nothing was changed.")
                raise typer.Exit(ExitCode.FAILED)
            return
        ask(self.out, self.preview, "Restore this backup?", "Nothing was changed.")
