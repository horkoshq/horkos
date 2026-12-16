"""Split the server tests into shards for `pytest --shard K/N`, so CI can spread them over runners.

Each test goes to one shard by the CRC-32 of its node id. The node id is the same on every system
and in every pytest-xdist worker, and each worker collects the tests itself, so every worker keeps
the same tests and each test runs in exactly one shard. The split needs no plugin.

Sources, checked 15 Dec 2026: pytest's pytest_collection_modifyitems must call pytest_deselected
for the tests it drops (https://docs.pytest.org/en/stable/reference/reference.html), and xdist's
workers must all collect the same tests in the same order
(https://pytest-xdist.readthedocs.io/en/stable/known-limitations.html).
"""

import zlib

import pytest


def parse_shard(text: str) -> tuple[int, int]:
    """`K/N` as `(K, N)`, refusing anything but whole numbers with 1 <= K <= N."""
    index, _, count = text.partition("/")
    shard = (int(index), int(count)) if index.isdigit() and count.isdigit() else (0, 0)
    if not 1 <= shard[0] <= shard[1]:
        raise pytest.UsageError(f"--shard takes K/N with 1 <= K <= N, such as 1/3, not {text!r}")
    return shard


def in_shard(nodeid: str, shard: tuple[int, int]) -> bool:
    """Whether the test `nodeid` belongs to `shard`, as `(K, N)`."""
    index, count = shard
    return zlib.crc32(nodeid.encode("utf-8")) % count == index - 1


def keep_shard(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Keep only the tests of the shard `--shard` names, and report the others as deselected."""
    value = config.getoption("shard")
    if value is None:
        return
    shard = parse_shard(value)
    kept = [item for item in items if in_shard(item.nodeid, shard)]
    dropped = [item for item in items if not in_shard(item.nodeid, shard)]
    config.hook.pytest_deselected(items=dropped)
    items[:] = kept
