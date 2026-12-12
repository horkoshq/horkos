"""Backup names: where a copy of a file goes before a migration changes it.

A backup sits beside its file and names the version it holds: horkos.yaml.v1.bak, ledger.db.v1.bak.
A second backup of the same version is ledger.db.v1-2.bak, then -3 and on, so a backup is never
overwritten. horkos config migrate and the ledger's migrations both name their backups here.
"""

import re
from pathlib import Path


def backup_path(path: Path, version: int) -> Path:
    """The first free backup name: <name>.v1.bak, then <name>.v1-2.bak and on."""
    candidate, number = path.with_name(f"{path.name}.v{version}.bak"), 1
    while candidate.exists():
        number += 1
        candidate = path.with_name(f"{path.name}.v{version}-{number}.bak")
    return candidate


def newest_backup(path: Path) -> Path | None:
    """The backup of `path` made last, by its time on disk, or None when there is none."""
    pattern = re.compile(rf"{re.escape(path.name)}\.v\d+(?:-\d+)?\.bak")
    found = [each for each in path.parent.iterdir() if pattern.fullmatch(each.name)]
    if not found:
        return None
    return max(found, key=lambda each: (each.stat().st_mtime_ns, each.name))
