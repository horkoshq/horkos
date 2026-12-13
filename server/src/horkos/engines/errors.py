"""How engines fail: EngineError for a turn that couldn't finish, and three exceptions for misuse.

Two kinds of failure, kept apart on purpose:

- **The engine or its provider failed**: the sign-in expired, a rate limit hit, the network
  dropped. The turn ends with a TurnFailed event that holds an EngineError. It's never raised:
  the room reads it from the stream, like every other outcome, and the retry logic (P1.11-5)
  decides what to do from its kind. When a session can't even start, start() raises StartFailed,
  which carries the same EngineError.
- **The caller broke a rule**: a second turn while one runs (SessionBusy), a turn after stop
  (SessionClosed), or a spec the engine can't run (SpecRefused). These are raised at once, because
  they're bugs or config mistakes in the room, and retrying can't fix them.
"""

import math
from dataclasses import dataclass
from typing import Literal, get_args

from horkos.engines.values import check_text, check_type

type ErrorKind = Literal[
    "auth_expired",
    "rate_limited",
    "overloaded",
    "network",
    "timeout",
    "invalid_request",
    "crashed",
    "unknown",
]
"""What went wrong, in terms every provider maps onto:

- auth_expired: the sign-in or key is no longer accepted; the operator must sign in again.
- rate_limited: too many requests or tokens for the account's limits; wait, then retry.
- overloaded: the provider is too busy right now; retry later.
- network: the connection failed or dropped.
- timeout: the provider or the engine's process didn't answer in time.
- invalid_request: the provider refused the request itself, such as a prompt too long.
- crashed: the engine's own process or code failed.
- unknown: none of the above, or the engine can't tell.
"""

ERROR_KINDS: tuple[ErrorKind, ...] = get_args(ErrorKind.__value__)
"""Every ErrorKind, in the order above."""


@dataclass(frozen=True, slots=True, kw_only=True)
class EngineError:
    """Why a turn couldn't finish: the error inside a TurnFailed event. Not an exception.

    Each engine maps its provider's errors onto `kind`, so the room's retry logic works the same
    for every engine. `message` is for the operator, in plain words; `detail` is for logs, such as
    a status code or the provider's own error type. Neither may hold a key, token or password.
    """

    kind: ErrorKind
    """What went wrong, from the fixed set in ErrorKind."""
    message: str
    """What happened, for the operator, such as "The sign-in has expired."."""
    retryable: bool
    """Whether the same turn could succeed if tried again later, unchanged. The engine sets it,
    since only it knows, for example, whether a timeout came before or after the work began."""
    retry_after: float | None = None
    """Seconds to wait before retrying, when the provider said. Only on a retryable error."""
    detail: str | None = None
    """More about the error for logs, never shown as the message. Never a secret."""

    def __post_init__(self) -> None:
        if self.kind not in ERROR_KINDS:
            raise ValueError(f"kind must be one of {', '.join(ERROR_KINDS)}, got {self.kind!r}.")
        check_text("message", self.message)
        check_type("retryable", self.retryable, bool)
        if self.retry_after is not None:
            if not self.retryable:
                raise ValueError("retry_after is set, but the error isn't retryable.")
            check_type("retry_after", self.retry_after, (int, float))
            if not math.isfinite(self.retry_after) or self.retry_after < 0:
                raise ValueError(f"retry_after must be 0 or more seconds, got {self.retry_after}.")
        if self.detail is not None:
            check_text("detail", self.detail)

    @property
    def code(self) -> str:
        """Its code in horkos.errors: engine. and its kind, hyphenated: engine.auth-expired."""
        return "engine." + self.kind.replace("_", "-")


class SessionBusy(RuntimeError):  # noqa: N818 (named for what happened, as the events are)
    """turn() was called while a turn of the same session was still running.

    A session runs one turn at a time. A turn runs from the turn() call until its stream ends or
    is closed. This is a bug in the caller, never an engine failure.
    """

    code = "engine.misused"


class SessionClosed(RuntimeError):  # noqa: N818 (named for what happened, as the events are)
    """turn() was called on a session after stop(). Start a new session instead."""

    code = "engine.misused"


class SpecRefused(ValueError):  # noqa: N818 (named for what happened, as the events are)
    """start() can't run this spec on this engine, such as an effort on an engine with no effort
    levels, or a resume id on an engine that can't resume. Its message says what to change."""

    code = "engine.spec-refused"


class StartFailed(Exception):  # noqa: N818 (named for what happened, as the events are)
    """start() couldn't start the session because of the engine or its provider, such as an
    expired sign-in or a network failure. `error` says what went wrong, as TurnFailed would."""

    def __init__(self, error: EngineError) -> None:
        check_type("error", error, EngineError)
        super().__init__(error.message)
        self.error = error
        """What went wrong, and whether retrying could help."""
        self.code = error.code
        """Its code in horkos.errors, from the error's kind."""
