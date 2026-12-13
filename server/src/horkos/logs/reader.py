"""Reading the logs folder: every segment, merged in time order, filtered, and followed.

A line that isn't a whole JSON record is skipped and counted: the end of a file being written, or
a file cut short by a crash. Copies of the start-up record that begin a rotated segment are
skipped too, so a record is read once. Files are opened to read only, and closed after each pass,
so a reader never stops a writer from starting a new segment or deleting an old one.
"""

import heapq
import json
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import cast

from horkos.logs.prune import segments

type Line = dict[str, object]
REQUIRED = {"time", "level", "event", "message"}


@dataclass(slots=True)
class Tally:
    """Lines skipped because they weren't whole records."""

    skipped: int = 0


def parse(text: str, tally: Tally) -> Line | None:
    """One line as a record, or None, counted in `tally`, when it isn't one. None, uncounted,
    for the copy of a start-up record that begins a rotated segment."""
    try:
        found = json.loads(text)
    except ValueError:
        tally.skipped += 1
        return None
    if not isinstance(found, dict) or not set(cast(dict[str, object], found)) >= REQUIRED:
        tally.skipped += 1
        return None
    line = cast(Line, found)
    fields = line.get("fields")
    if isinstance(fields, dict) and cast(dict[str, object], fields).get("repeated") is True:
        return None
    return line


def read_segment(path: Path, tally: Tally, start: int = 0) -> tuple[list[Line], int]:
    """The whole records in `path` from byte `start`, and the offset after the last whole line:
    a line still being written is left for the next read."""
    try:
        with path.open("rb") as file:
            file.seek(start)
            data = file.read()
    except OSError:  # Deleted since it was listed.
        return [], start
    end = data.rfind(b"\n") + 1
    lines = [parse(text, tally) for text in data[:end].decode("utf-8", "replace").splitlines()]
    return [line for line in lines if line is not None], start + end


def when(line: Line) -> datetime:
    return datetime.fromisoformat(str(line["time"]))


def read_all(folder: Path, tally: Tally) -> Iterator[Line]:
    """Every record in `folder`, in time order across the segments of every process."""
    found = [read_segment(path, tally)[0] for path in segments(folder)]
    return heapq.merge(*found, key=when)


def context_of(line: Line) -> dict[str, object]:
    found = line.get("context")
    return cast(dict[str, object], found) if isinstance(found, dict) else {}


def error_of(line: Line) -> dict[str, object]:
    found = line.get("error")
    return cast(dict[str, object], found) if isinstance(found, dict) else {}


@dataclass(slots=True)
class Follower:
    """Reads what's new in `folder` at each poll: new lines, and new segments."""

    folder: Path
    tally: Tally = field(default_factory=Tally)
    offsets: dict[Path, int] = field(default_factory=dict[Path, int])

    def skip_existing(self) -> None:
        """Start from the end of every segment there now."""
        for path in segments(self.folder):
            self.offsets[path] = read_segment(path, self.tally, 0)[1]

    def poll(self) -> list[Line]:
        found: list[list[Line]] = []
        for path in segments(self.folder):
            lines, self.offsets[path] = read_segment(path, self.tally, self.offsets.get(path, 0))
            found.append(lines)
        self.offsets = {path: at for path, at in self.offsets.items() if path.exists()}
        return list(heapq.merge(*found, key=when))


def follow(
    follower: Follower,
    show: Callable[[Line], object],
    *,
    every: float = 0.5,
    keep_going: Callable[[], bool] = lambda: True,
) -> None:
    """Show each new record as it's written, until `keep_going` says to stop or Ctrl-C."""
    while keep_going():
        for line in follower.poll():
            show(line)
        time.sleep(every)
