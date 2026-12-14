"""What horkos repos add writes for a clone: an id from its folder's name, and its path."""

import re
from pathlib import Path


def suggest_id(path: Path, taken: tuple[str, ...]) -> str:
    """An id from the folder's name, as the migration from version 1 makes one, made unique."""
    words = re.sub(r"[^a-z0-9]+", "-", path.name.lower())
    words = re.sub(r"^[^a-z]+", "", words)[:30].strip("-") or "repo"
    found, number = words, 2
    while found in taken:
        found, number = f"{words}-{number}", number + 1
    return found


def written_path(path: Path, home: Path) -> str:
    """How horkos.yaml writes `path`: from ~ with forward slashes when it's in your home folder,
    so the file reads the same on every system; else as it is."""
    try:
        return "~/" + path.relative_to(home).as_posix()
    except ValueError:
        return str(path)
