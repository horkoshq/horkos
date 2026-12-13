"""checks.py: a credential comes from the Authorization header only, and never from the URL."""

import pytest

from horkos.access import bearer, in_url, new_access_token


@pytest.mark.parametrize(
    ("header", "found"),
    [("Bearer abc", "abc"), ("bearer   abc ", "abc"), ("BEARER abc", "abc"), ("Basic abc", None),
     ("Bearer", None), ("Bearer ", None), ("", None), ("Bearer " + "x" * 513, None)],
)  # fmt: skip
def test_bearer_reads_only_the_bearer_scheme(header: str, found: str | None) -> None:
    """Another scheme carries no Bearer credential, so it's answered as none, with no error."""
    assert bearer({"Authorization": header} if header else {}) == found


@pytest.mark.parametrize(
    ("path", "query"),
    [("/x", "access_token=abc"), ("/x", "ACCESS_TOKEN=abc"), ("/x", "a=1&access_token="),
     ("/x", "t={token}"), ("/x", "t=horkos%5Flocal%5Fabc"), ("/{token}", ""),
     ("/x", "code=horkos_code_abc"), ("/x", "s=horkos_session_abc")],
)  # fmt: skip
def test_a_credential_in_the_address_is_found(path: str, query: str) -> None:
    """An address ends up in logs, history and Referer headers: RFC 6750, section 5.3."""
    token = new_access_token()
    assert in_url(path.format(token=token), query.format(token=token))


def test_an_ordinary_address_carries_none() -> None:
    assert not in_url("/api/auth/session", "")
    assert not in_url("/healthz", "token=abc&code=1")
