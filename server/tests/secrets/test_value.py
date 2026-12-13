"""value.py: a SecretValue never prints, pickles, copies or serializes, and compares in constant
time. Each test is one way a value could leak, named in its title."""

import copy
import json
import logging
import pickle
import traceback

import pytest

from horkos.secrets import SecretValue, revealed_values
from horkos.secrets import value as value_module
from tests.secrets.kit import plain_secret, token


@pytest.fixture
def text() -> str:
    return token("github-classic")


def test_str_and_repr_are_masked(text: str) -> None:
    secret = SecretValue(text)
    assert str(secret) == repr(secret) == "SecretValue(****)"
    assert f"{secret}" == "SecretValue(****)"
    assert "%s %r" % (secret, secret) == "SecretValue(****) SecretValue(****)"  # noqa: UP031
    assert str([secret]) == "[SecretValue(****)]"


@pytest.mark.parametrize("spec", [">60", ".4", "s", "<10"])
def test_a_format_spec_raises(text: str, spec: str) -> None:
    with pytest.raises(TypeError, match="format spec"):
        format(SecretValue(text), spec)


def test_pickle_copy_and_json_raise(text: str) -> None:
    secret = SecretValue(text)
    for attempt in (pickle.dumps, copy.copy, copy.deepcopy, json.dumps):
        with pytest.raises(TypeError):
            attempt(secret)
    with pytest.raises(TypeError):
        secret.__getstate__()
    # A default that stringifies gets the mask, never the text.
    assert json.dumps({"key": secret}, default=str) == '{"key": "SecretValue(****)"}'


def test_logging_shows_the_mask(text: str) -> None:
    # The records a logger makes, formatted as a handler would, so nothing is logged for real.
    formatter = logging.Formatter("%(message)s")
    masked = SecretValue(text)
    lines = [
        formatter.format(logging.makeLogRecord({"msg": "key is %s", "args": (masked,)})),
        formatter.format(logging.makeLogRecord({"msg": masked})),
    ]
    assert lines == ["key is SecretValue(****)", "SecretValue(****)"]


def test_a_traceback_shows_the_mask(text: str) -> None:
    secret = SecretValue(text)
    try:
        raise ValueError(secret)
    except ValueError:
        printed = traceback.format_exc()
    assert text not in printed
    assert "SecretValue(****)" in printed


def test_it_holds_only_text() -> None:
    with pytest.raises(TypeError, match="holds text"):
        SecretValue(b"bytes")  # type: ignore[arg-type]


def test_reveal_is_the_only_way_to_the_text(text: str) -> None:
    secret = SecretValue(text)
    assert secret.reveal() == text
    assert not hasattr(secret, "__dict__")
    assert not hasattr(secret, "text")


def test_comparison_is_constant_time_and_only_with_secret_values(
    text: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    called: list[bool] = []
    original = value_module.hmac.compare_digest

    def watched(a: bytes, b: bytes) -> bool:
        called.append(True)
        return original(a, b)

    monkeypatch.setattr(value_module.hmac, "compare_digest", watched)
    assert SecretValue(text) == SecretValue(text)
    assert SecretValue(text) != SecretValue(plain_secret())
    assert called == [True, True]
    assert SecretValue(text) != text  # A str is never equal, so no code compares with one.


def test_it_isnt_hashable(text: str) -> None:
    with pytest.raises(TypeError):
        hash(SecretValue(text))


def test_revealed_values_are_remembered_once_and_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    fresh = value_module.deque[SecretValue](maxlen=3)
    monkeypatch.setattr(value_module, "_revealed", fresh)
    first, second = SecretValue(plain_secret()), SecretValue(plain_secret())
    first.reveal()
    SecretValue(first.reveal()).reveal()  # The same text twice is kept once.
    second.reveal()
    assert revealed_values() == [first, second]
    for _ in range(3):
        SecretValue(plain_secret()).reveal()
    assert first not in revealed_values()
    assert len(revealed_values()) == 3
