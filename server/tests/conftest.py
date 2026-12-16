"""Settings shared by every test."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings

from tests.log_kit import Logs
from tests.shard_kit import keep_shard, parse_shard

# Typer forces a color terminal when one of these is set, and GitHub Actions sets GITHUB_ACTIONS.
# Typer reads them when it is first imported, so they are cleared here, before any test imports it.
# The CLI's output in the tests is then the same in CI as on a contributor's machine.
for _name in ("GITHUB_ACTIONS", "FORCE_COLOR", "PY_COLORS"):
    os.environ.pop(_name, None)

# In the tests, an unregistered log event, a field no log can hold, or a failure inside the log
# writer raises instead of being logged around (horkos.logs.events.strict). Set here, before any
# test imports Horkos, so the server processes the tests start inherit it too. HORKOS_LOG_LEVEL
# is cleared, so a contributor's own setting can't change what the tests see.
os.environ["HORKOS_LOG_STRICT"] = "1"
os.environ.pop("HORKOS_LOG_LEVEL", None)

# The property tests' profiles, in tests/ledger/properties/. "ci" runs by default, here and in CI:
# a fixed number of examples, derandomized, with no deadline, since a disk sync's time varies, and
# no example database, so every run is the same. "local" runs ten times as many, randomized, and
# keeps the failing examples it finds in server/.hypothesis/:
#     uv --directory server run --locked pytest tests/ledger/properties --hypothesis-profile local
# Registered here, before pytest reads --hypothesis-profile. Source, checked 12 Dec 2026:
# https://hypothesis.readthedocs.io/en/latest/reference/api.html#settings-profiles
settings.register_profile(
    "ci",
    max_examples=40,
    stateful_step_count=20,
    derandomize=True,
    deadline=None,
    database=None,
    print_blob=True,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.register_profile(
    "local",
    max_examples=400,
    stateful_step_count=40,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile("ci")


def pytest_addoption(parser: pytest.Parser) -> None:
    """`--shard K/N` runs only shard K of N, as CI's Windows legs do: see tests/shard_kit.py."""
    parser.addoption("--shard", metavar="K/N", help="run only shard K of N of the tests")


def pytest_configure(config: pytest.Config) -> None:
    """Refuse a bad `--shard` before any test is collected."""
    value = config.getoption("shard")
    if value is not None:
        parse_shard(value)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Keep only the shard's tests, when `--shard` names one."""
    keep_shard(config, items)


@pytest.fixture(autouse=True)
def state_home(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The standard state root for the test, through HORKOS_STATE_HOME, so no test, and no process
    a test starts, ever makes a folder in the real one. One per test, so each starts empty."""
    root = tmp_path_factory.mktemp("state-home")
    monkeypatch.setenv("HORKOS_STATE_HOME", str(root))
    return root


# The sample repo, Acme Platform: `sample_build` builds it once per session, and `sample_repo`
# gives each test a fresh copy. See tests/sample/fixtures.py and "The sample repo" in
# CONTRIBUTING.md. Imported here, below the variables cleared at the top, because it imports Typer.
from tests.sample.fixtures import sample_build, sample_repo  # noqa: E402

__all__ = ["sample_build", "sample_repo"]


@pytest.fixture
def logs(tmp_path: Path) -> Iterator[Logs]:
    """The log pipeline, at debug level, writing JSON lines to a buffer and files to tmp_path."""
    found = Logs(tmp_path / "test-logs")
    yield found
    found.close()
