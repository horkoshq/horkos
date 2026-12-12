"""FileChange: one file of a planned change, before and after."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FileChange:
    """One file of a change: its text before and after, and its fingerprint as read."""

    path: Path
    """The file written, with links followed."""
    name: str
    """The file as messages and diffs name it: horkos.yaml, or a role file's path from the
    folder that holds it, such as roles/reviewer.md."""
    old_text: str | None
    """The text as read, or None for a file that isn't there yet."""
    new_text: str
    fingerprint: str
    """The fingerprint of the file as read: sha256:<hex>, or absent."""
    diff: str
    """The change as a unified diff, empty when there's none."""

    @property
    def changed(self) -> bool:
        return self.old_text != self.new_text
