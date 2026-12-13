"""formats.py: the three credentials' shapes, their randomness, and the filter that masks them."""

from collections.abc import Callable

import pytest

from horkos.access import formats
from horkos.logs.redact import scrub
from horkos.secrets.config_guard import TOKEN_FORMATS, looks_like_token, scan


def test_each_credential_has_its_prefix_and_length() -> None:
    """256-bit tokens and sessions, 128-bit codes: lengths as secrets.token_urlsafe makes them."""
    token, code = formats.new_access_token(), formats.new_sign_in_code()
    session = formats.new_session_token()
    assert token.startswith("horkos_local_")
    assert len(token) == len("horkos_local_") + 43
    assert code.startswith("horkos_code_")
    assert len(code) == len("horkos_code_") + 22
    assert session.startswith("horkos_session_")
    assert len(session) == len("horkos_session_") + 43
    assert formats.WHOLE_TOKEN.fullmatch(token) is not None
    assert len(token) == formats.TOKEN_LENGTH


def test_every_new_value_differs() -> None:
    """A guessable or repeated value would let anyone who saw one predict the next."""
    assert len({formats.new_access_token() for _ in range(200)}) == 200
    assert len({formats.new_sign_in_code() for _ in range(200)}) == 200


def test_the_server_keeps_digests_of_one_length() -> None:
    """compare_digest leaks only lengths, so every digest is 32 bytes, whatever the value."""
    assert {len(formats.digest(each)) for each in ("", "x", formats.new_access_token())} == {32}
    assert formats.digest("a") != formats.digest("b")


@pytest.mark.parametrize("make", [formats.new_access_token, formats.new_sign_in_code,
                                  formats.new_session_token])  # fmt: skip
def test_a_credential_in_a_log_line_is_masked(make: Callable[[], str]) -> None:
    """A value that slips into a log, in an exception's text say, is replaced by the filter."""
    value = make()
    assert value not in scrub(f"failed to call with {value} in it", [])
    prefix = next(each for each in formats.PREFIXES if value.startswith(each))
    cut = value[: len(prefix) + 20]  # The prefix and 20 characters of the value.
    assert cut not in scrub(f"cut short: {cut}", [])
    assert any(pattern.search(value) for pattern in TOKEN_FORMATS)


def test_a_credential_pasted_into_horkos_yaml_is_refused() -> None:
    """The config guard finds a token in any value, such as a URL in a note."""
    token = formats.new_access_token()
    assert looks_like_token(f"http://127.0.0.1:8787/?t={token}")
    assert [each.path for each in scan({"project": {"name": token}})] == [("project", "name")]


def test_carries_credential_sees_each_prefix() -> None:
    assert formats.carries_credential("a=horkos_session_abc")
    assert not formats.carries_credential("horkos_other")
