"""errors.py: EngineError's checks, and the exceptions for misuse and a failed start."""

from typing import Any

import pytest

from horkos.engines import (
    ERROR_KINDS,
    EngineError,
    SessionBusy,
    SessionClosed,
    SpecRefused,
    StartFailed,
)


def error(**fields: Any) -> EngineError:
    values: dict[str, Any] = {"kind": "rate_limited", "message": "Slow down.", "retryable": True}
    return EngineError(**(values | fields))


def test_the_kinds_are_provider_neutral() -> None:
    assert ERROR_KINDS == (
        "auth_expired",
        "rate_limited",
        "overloaded",
        "network",
        "timeout",
        "invalid_request",
        "crashed",
        "unknown",
    )


def test_a_valid_error() -> None:
    made = error(retry_after=1.5, detail="HTTP 429")
    assert (made.kind, made.retryable, made.retry_after, made.detail) == (
        "rate_limited",
        True,
        1.5,
        "HTTP 429",
    )


@pytest.mark.parametrize(
    ("fields", "problem", "message"),
    [
        ({"kind": "quota"}, ValueError, "kind must be one of auth_expired"),
        ({"message": " "}, ValueError, "message must not be empty"),
        ({"message": 7}, TypeError, "message must be a string"),
        ({"retryable": 1}, TypeError, "retryable must be a bool"),
        ({"retryable": False, "retry_after": 2}, ValueError, "isn't retryable"),
        ({"retry_after": "2"}, TypeError, "retry_after must be an int or float"),
        ({"retry_after": True}, TypeError, "retry_after must be an int or float"),
        ({"retry_after": -1}, ValueError, "0 or more seconds"),
        ({"retry_after": float("inf")}, ValueError, "0 or more seconds"),
        ({"detail": ""}, ValueError, "detail must not be empty"),
    ],
)
def test_a_bad_error_is_refused(
    fields: dict[str, Any], problem: type[Exception], message: str
) -> None:
    with pytest.raises(problem, match=message):
        error(**fields)


def test_misuse_errors_are_kinds_of_their_builtin() -> None:
    assert issubclass(SessionBusy, RuntimeError)
    assert issubclass(SessionClosed, RuntimeError)
    assert issubclass(SpecRefused, ValueError)


def test_start_failed_carries_its_error() -> None:
    failed = StartFailed(error(kind="auth_expired", retryable=False, message="Sign in again."))
    assert failed.error.kind == "auth_expired"
    assert str(failed) == "Sign in again."
    with pytest.raises(TypeError, match="error must be an EngineError"):
        StartFailed("expired")  # type: ignore[arg-type]
