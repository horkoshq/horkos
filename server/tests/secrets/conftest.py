"""Every secrets test runs against the fake keychain, never the real one, with a clean environment.

The allowlist is emptied for the test and the fake admitted in its place, so even a bug that
reached for the real keychain would find none. test_keychain_real.py opts out, by name.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from horkos.secrets import backends, keychain
from tests.secrets.kit import FAKE, FakeBackend


@pytest.fixture
def fake() -> FakeBackend:
    return FakeBackend()


@pytest.fixture(autouse=True)
def fake_keychain(
    request: pytest.FixtureRequest,
    fake: FakeBackend,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Iterator[FakeBackend]:
    """The fake as the only keychain, no HORKOS_SECRET_ or keyring variable, and keyring's own
    config file pointed at one the test may write."""
    for name in list(os.environ):
        if name.upper().startswith(("HORKOS_SECRET_", "PYTHON_KEYRING_BACKEND")):
            monkeypatch.delenv(name)
    config = tmp_path / "keyringrc.cfg"
    monkeypatch.setattr(backends, "_keyring_config", lambda: str(config))
    if request.node.path.name == "test_keychain_real.py":
        yield fake
        return
    monkeypatch.setattr(keychain, "ALLOWED", {})
    monkeypatch.setattr(backends, "ALLOWED", {})
    monkeypatch.setitem(backends.ADMITTED_FOR_TESTS, FAKE, lambda: fake)
    yield fake
