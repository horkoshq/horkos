"""Pacing: every wait goes through turn.sleep, so these tests patch it and count the seconds asked
for, never the wall clock."""

import asyncio

import pytest

from horkos.engines.fake import PACE, FakeEngine, FakeScript, Say, Wait
from horkos.engines.fake import turn as turn_module
from tests.engines.fake.helpers import play

SCRIPT = FakeScript(default=(Say("one two three"), Wait(2), Say("done", chunk="whole")))


def recorded_sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Patch sleep to return at once, and return the list of seconds each call asked for."""
    asked: list[float] = []

    async def sleep(seconds: float, interrupted: asyncio.Event) -> None:
        asked.append(seconds)

    monkeypatch.setattr(turn_module, "sleep", sleep)
    return asked


@pytest.mark.asyncio
async def test_time_scale_zero_never_sleeps(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = recorded_sleeps(monkeypatch)
    await play(FakeEngine(SCRIPT, time_scale=0), "go")
    assert asked == []


@pytest.mark.parametrize("scale", [1.0, 0.5, 3])
@pytest.mark.asyncio
async def test_every_wait_and_chunk_scales_with_time_scale(
    monkeypatch: pytest.MonkeyPatch, scale: float
) -> None:
    asked = recorded_sleeps(monkeypatch)
    await play(FakeEngine(SCRIPT, time_scale=scale), "go")
    # A PACE before each of the three words, the Wait, then a PACE before "done".
    expected = [PACE * scale] * 3 + [2 * scale] + [PACE * scale]
    assert asked == pytest.approx(expected)


def test_pace_is_natural_streaming() -> None:
    assert 0.01 <= PACE <= 0.1


@pytest.mark.asyncio
async def test_sleep_ends_at_its_time() -> None:
    async with asyncio.timeout(5):
        await turn_module.sleep(0.001, asyncio.Event())


@pytest.mark.asyncio
async def test_sleep_ends_early_when_interrupted() -> None:
    interrupted = asyncio.Event()
    asyncio.get_running_loop().call_soon(interrupted.set)
    async with asyncio.timeout(5):
        await turn_module.sleep(3600, interrupted)
