"""log_context: what was in progress, carried into tasks and threads without passing it by hand."""

import asyncio
import contextvars
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from horkos.logs import KEYS, current_context, event, log_context, run_in_thread_with_context
from tests.log_kit import Logs


def test_contexts_nest_merge_and_restore() -> None:
    assert current_context() == {}
    with log_context(room="acme", agent="lead"):
        with log_context(agent="reviewer", unit="T-18", turn=None, session=""):
            assert current_context() == {"room": "acme", "agent": "reviewer", "unit": "T-18"}
        assert current_context() == {"room": "acme", "agent": "lead"}
    assert current_context() == {}


def test_keys_come_in_their_order_and_only_known_ones() -> None:
    with log_context(trace_id="t", command="ledger migrate", request_id="r"):
        assert list(current_context()) == ["request_id", "command", "trace_id"]
    assert KEYS[0] == "request_id"
    with pytest.raises(ValueError, match="not colour"), log_context(colour="red"):  # pyright: ignore[reportArgumentType]
        pass


def test_a_record_carries_the_context(logs: Logs) -> None:
    with log_context(request_id="7f3a"):
        event("request.started", "GET / arrived from 127.0.0.1.")
    assert logs.one("request.started")["context"] == {"request_id": "7f3a"}


@pytest.mark.asyncio
async def test_tasks_and_to_thread_keep_the_context() -> None:
    async def in_task() -> dict[str, str]:
        await asyncio.sleep(0)
        return current_context()

    with log_context(unit="T-18"):
        task = asyncio.create_task(in_task())
        threaded = await asyncio.to_thread(current_context)
    assert await task == {"unit": "T-18"}
    assert threaded == {"unit": "T-18"}
    assert current_context() == {}


def test_a_thread_started_with_the_helper_keeps_it_and_a_bare_one_does_not() -> None:
    seen: dict[str, dict[str, str]] = {}

    def look(name: str) -> None:
        seen[name] = current_context()

    with log_context(agent="lead"):
        run_in_thread_with_context(look, "helper", name="helper").join()
        bare = threading.Thread(target=look, args=("bare",))
        bare.start()
        bare.join()
        with ThreadPoolExecutor(1) as pool:
            pool.submit(contextvars.copy_context().run, look, "executor").result()
    assert seen["helper"] == {"agent": "lead"}
    assert seen["executor"] == {"agent": "lead"}
    inherits = getattr(sys.flags, "thread_inherit_context", 0)  # 3.14: on for free-threaded.
    assert seen["bare"] == ({"agent": "lead"} if inherits else {})
