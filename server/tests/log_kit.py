"""The `logs` fixture's kit: the pipeline started for one test, and what it wrote, parsed."""

import io
import json
import re
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path

from horkos.logs import LogSettings, flush_logs, running, start_logging, stop_logging
from horkos.logs.reader import Tally, error_of, read_all

type Record = dict[str, object]
LOGGED = re.compile(r"code: ([a-z]+\.[a-z-]+) · id: ([0-9a-f]{8})")
"""The line a logged command's failure ends with: its code, and the id to find it in the log."""


def logged_ids(folder: Path) -> list[str]:
    """The ids of every error recorded in the log files of `folder`."""
    found = [error_of(line).get("id") for line in read_all(folder, Tally())]
    return [str(each) for each in found if each]


class Logs:
    """What was logged during a test: on the console, as JSON lines, and in the files."""

    def __init__(self, folder: Path, level: str = "debug") -> None:
        self.folder = folder
        self.stream = io.StringIO()
        settings = LogSettings(level, level)  # pyright: ignore[reportArgumentType]
        self.running = start_logging(settings, folder, console=self.stream, log_format="json")

    def flush(self) -> None:
        assert flush_logs(), "the log writer didn't catch up within 5 seconds"

    @property
    def text(self) -> str:
        self.flush()
        return self.stream.getvalue()

    def lines(self) -> list[Record]:
        """Every record on the console, in order."""
        return [json.loads(line) for line in self.text.splitlines() if line.startswith("{")]

    def events(self, name: str) -> list[Record]:
        """The records of the event `name`."""
        return [line for line in self.lines() if line["event"] == name]

    def one(self, name: str) -> Record:
        """The one record of the event `name`."""
        found = self.events(name)
        assert len(found) == 1, (
            f"{len(found)} records of {name}: {[line['message'] for line in found]}"
        )
        return found[0]

    def from_files(self, name: str) -> Record:
        """The one record of the event `name` in the files: for one the console leaves out."""
        found = [line for line in self.files() if line["event"] == name]
        assert len(found) == 1, f"{len(found)} records of {name} in the files"
        return found[0]

    def files(self) -> list[Record]:
        """Every record in the files, in time order."""
        self.flush()
        return list(read_all(self.folder, Tally())) if self.folder.is_dir() else []

    def close(self) -> None:
        failures = list(self.running.writer.failures)
        if running() is self.running:
            stop_logging()
        assert not failures, f"the log writer failed: {failures!r}"


T0 = datetime(2026, 12, 13, 9, 30, tzinfo=UTC)
"""When the records `record` makes start, unless told otherwise."""


def record(
    event: str = "server.listening",
    message: str = "Listening on http://127.0.0.1:8787.",
    *,
    at: float = 0,
    level: str = "info",
    context: Mapping[str, object] | None = None,
    fields: Mapping[str, object] | None = None,
    pid: int = 4411,
    error: Mapping[str, object] | None = None,
) -> Record:
    """A record as a file holds it, `at` seconds after T0."""
    line: Record = {
        "time": (T0 + timedelta(seconds=at)).isoformat(timespec="microseconds"),
        "level": level, "event": event, "message": message, "context": dict(context or {}),
        "fields": dict(fields or {}), "process": {"pid": pid, "logger": "horkos.server"},
    }  # fmt: skip
    if error is not None:
        line["error"] = dict(error)
    return line


def write_segment(folder: Path, lines: list[Record], *, pid: int = 4411, at: float = 0) -> Path:
    """A segment of `pid`, started `at` seconds after T0, holding `lines`."""
    folder.mkdir(parents=True, exist_ok=True)
    stamp = (T0 + timedelta(seconds=at)).strftime("%Y-%m-%dT%H-%M-%S.%fZ")
    path = folder / f"horkos-{stamp}-{pid}.jsonl"
    text = "".join(json.dumps(line) + "\n" for line in lines)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path
