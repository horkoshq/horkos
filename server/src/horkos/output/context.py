"""The home screen's context lines: Project, Room and Needs you.

Later units register a provider for each line. A provider returns the line's value, or None when
it doesn't know it. Each one runs in its own thread and gets its own short timeout: a provider that
fails, returns None or runs out of time leaves its line out. Nothing prints `unknown`, and with no
line known the home screen leaves the block out.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from horkos.output.tones import ToneName

DEFAULT_TIMEOUT_SECONDS = 0.5


@dataclass(frozen=True, slots=True)
class ContextValue:
    """A context line's value, and its tone when it has one: a needs-you count uses ready."""

    text: str
    tone: ToneName | None = None


Provider = Callable[[], ContextValue | None]


@dataclass(frozen=True, slots=True)
class ContextLine:
    """A registered context line: its label, its provider and how long the provider may take."""

    label: str
    provider: Provider
    timeout: float = DEFAULT_TIMEOUT_SECONDS


_LINES: list[ContextLine] = []


def register_context_line(
    label: str, provider: Provider, timeout: float = DEFAULT_TIMEOUT_SECONDS
) -> None:
    """Add a context line, shown in registration order. A label registered again is replaced."""
    if timeout <= 0:
        raise ValueError("a context line's timeout must be above zero")
    _LINES[:] = [line for line in _LINES if line.label != label]
    _LINES.append(ContextLine(label, provider, timeout))


def context_lines() -> list[ContextLine]:
    """The registered context lines, in order."""
    return list(_LINES)


def clear_context_lines() -> None:
    """Remove every context line. For tests."""
    _LINES.clear()


class _Run:
    """One provider running on a daemon thread, so one that hangs never holds up the exit."""

    def __init__(self, line: ContextLine) -> None:
        self.line = line
        self.value: ContextValue | None = None
        self.thread = threading.Thread(target=self._call, daemon=True)
        self.thread.start()

    def _call(self) -> None:
        try:
            self.value = self.line.provider()
        except Exception:  # A provider that fails leaves its line out, like one that times out.
            self.value = None


def resolve(lines: list[ContextLine] | None = None) -> list[tuple[str, ContextValue]]:
    """Run every provider at once and return the lines whose value is known in time."""
    started = time.monotonic()
    runs = [_Run(line) for line in (context_lines() if lines is None else lines)]
    known: list[tuple[str, ContextValue]] = []
    for run in runs:
        run.thread.join(max(0.0, started + run.line.timeout - time.monotonic()))
        if not run.thread.is_alive() and run.value is not None and run.value.text:
            known.append((run.line.label, run.value))
    return known
