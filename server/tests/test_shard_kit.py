"""The split of the tests into shards for `pytest --shard K/N`, in tests/shard_kit.py."""

import pytest

from tests.shard_kit import in_shard, parse_shard

NODEIDS = [f"tests/area_{n % 7}/test_{n}.py::test_case[{n}]" for n in range(600)]


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_every_test_runs_in_exactly_one_shard(count: int) -> None:
    """A test in no shard would never run in CI, and one in two would run twice."""
    for nodeid in NODEIDS:
        owners = [index for index in range(1, count + 1) if in_shard(nodeid, (index, count))]
        assert len(owners) == 1, (nodeid, owners)


@pytest.mark.parametrize("text", ["0/3", "4/3", "1/0", "3", "a/b", "-1/3", "1/3/5", ""])
def test_a_bad_shard_is_refused(text: str) -> None:
    """A mistyped shard must stop the run, not quietly run no tests or all of them."""
    with pytest.raises(pytest.UsageError, match="--shard takes K/N"):
        parse_shard(text)
