"""log_context: what was in progress when a record was written, carried without passing it by hand.

A record's `context` answers "where did this happen?": which request, room, thread, file (its id,
never its name), agent, unit, turn, session or CLI command. Code enters `log_context(...)` where
that work starts, and every record written inside, however deep, carries it. Nested contexts
merge, the inner value winning for a key, and leaving one restores the outer.

It's backed by a ContextVar, so it follows the work:
- asyncio: "If no context is provided, the Task copies the current context and later runs its
  coroutine in the copied context", so a task started inside a context keeps it.
- asyncio.to_thread: "the current contextvars.Context is propagated".
- A bare threading.Thread starts with an empty context on a default build ("If false, they will
  start with an empty context"; the flag "defaults true on free-threaded builds and false
  otherwise", 3.14), and loop.run_in_executor and executor.submit copy nothing. So start a thread
  with run_in_thread_with_context, and pass an executor `contextvars.copy_context().run`.
Sources, checked 13 Dec 2026: https://docs.python.org/3/library/asyncio-task.html,
https://docs.python.org/3/library/threading.html and https://docs.python.org/3/library/contextvars.html
"""

import threading
from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from types import MappingProxyType

KEYS = ("request_id", "room", "thread", "file", "agent", "unit", "turn", "session", "command",
        "trace_id")  # fmt: skip
"""The keys a context may hold, in the order a record shows them. trace_id is kept for tracing,
named as OpenTelemetry names it outside its own protocol, so tracing can be added later."""

_EMPTY: Mapping[str, str] = MappingProxyType({})
_CONTEXT: ContextVar[Mapping[str, str]] = ContextVar("horkos_log_context", default=_EMPTY)


@contextmanager
def log_context(**values: str | None) -> Generator[None]:
    """Add `values` to the context of every record written inside the block. A None or empty
    value leaves its key as it was. Raises ValueError for a key not in KEYS."""
    unknown = sorted(set(values) - set(KEYS))
    if unknown:
        raise ValueError(f"log_context takes {', '.join(KEYS)}, not {', '.join(unknown)}.")
    merged = dict(_CONTEXT.get())
    merged.update({key: str(value) for key, value in values.items() if value})
    token = _CONTEXT.set(MappingProxyType(merged))
    try:
        yield
    finally:
        _CONTEXT.reset(token)


def current_context() -> dict[str, str]:
    """The context now, its keys in KEYS' order, empty ones left out."""
    found = _CONTEXT.get()
    return {key: found[key] for key in KEYS if found.get(key)}


def run_in_thread_with_context[*A](
    target: Callable[[*A], object], *args: *A, name: str | None = None, daemon: bool = True
) -> threading.Thread:
    """Start a thread that runs `target(*args)` in a copy of the caller's context, so its records
    carry the same request, agent or unit. Returns the started thread."""
    context = copy_context()
    thread = threading.Thread(target=context.run, args=(target, *args), name=name, daemon=daemon)
    thread.start()
    return thread
