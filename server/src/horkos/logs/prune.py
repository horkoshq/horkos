"""Deleting old segments: past logging.keep_days, then the oldest while over max_total_mb.

Age goes by each file's last write. Size goes oldest first, and spares the newest segment of
every process, as that process may still be writing it, and the segment the caller writes. On
Windows, deleting a segment that another process holds open, such as a `horkos logs --follow`,
can fail: "DeleteFile fails if an application attempts to delete a file that has other handles
open for normal I/O". Such a file is skipped and tried again at the next rotation: pruning never
stops the writer. Source, checked 13 Dec 2026:
https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-deletefilew
"""

import contextlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

NAME = re.compile(r"horkos-(\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d\.\d{6}Z)-(\d+)\.jsonl")
MB = 1024 * 1024


@dataclass(frozen=True, slots=True)
class Caps:
    """How large a segment grows, how large the folder grows, and how long a segment is kept."""

    max_file_bytes: int
    max_total_bytes: int
    keep: timedelta


def segments(folder: Path) -> list[Path]:
    """Every segment in `folder`, oldest first: by start time, then pid."""
    found = [each for each in folder.iterdir() if NAME.fullmatch(each.name)]
    return sorted(found, key=lambda each: each.name)


def prune(folder: Path, caps: Caps, now: datetime, current: Path) -> list[Path]:
    """Delete what's past the caps in `folder`, never `current`; return what was deleted."""
    found = segments(folder)
    newest = {match[2]: each for each in found if (match := NAME.fullmatch(each.name))}
    spared = {current, *newest.values()}
    cutoff = (now - caps.keep).timestamp()
    deleted: list[Path] = []
    kept: list[tuple[Path, int]] = []
    for each in found:
        with contextlib.suppress(OSError):  # Gone already, or held open on Windows.
            stat = each.stat()
            if each != current and stat.st_mtime < cutoff:
                each.unlink()
                deleted.append(each)
                continue
            kept.append((each, stat.st_size))
    total = sum(size for _, size in kept)
    for each, size in kept:
        if total <= caps.max_total_bytes:
            break
        if each not in spared:
            with contextlib.suppress(OSError):
                each.unlink()
                deleted.append(each)
                total -= size
    return deleted
