from decimal import Decimal

import pytest

from horkos.engines import Usage
from horkos.engines.fake import FAKE_PRICES, FakeEngine, FakeScript, Say, Silent
from horkos.engines.fake.usage import price_for, tokens, turn_usage
from tests.engines.fake.helpers import SPEC, ended, play


@pytest.mark.parametrize(("text", "count"), [("", 0), ("a", 1), ("abcd", 1), ("abcde", 2)])
def test_a_token_is_four_characters_rounded_up(text: str, count: int) -> None:
    assert tokens(text) == count


def test_fake_fast_is_cheapest_and_fake_deep_dearest() -> None:
    fast, balanced, deep = (
        FAKE_PRICES[name] for name in ("fake-fast", "fake-balanced", "fake-deep")
    )
    for field in ("input", "cached_input", "output"):
        assert getattr(fast, field) < getattr(balanced, field) < getattr(deep, field)


def test_any_other_model_is_priced_in_the_middle() -> None:
    assert price_for("acme-large") == FAKE_PRICES["fake-balanced"]


def test_the_first_turn_has_no_cached_input() -> None:
    usage = turn_usage(
        instructions="x" * 40, input="y" * 8, said="z" * 9, turn=1, model="fake-deep"
    )
    # 12 input tokens at $10 and 3 output tokens at $40, per million.
    assert usage == Usage(
        input_tokens=12,
        output_tokens=3,
        cached_input_tokens=0,
        model="fake-deep",
        cost_usd=Decimal("0.00024"),
    )


def test_later_turns_read_the_instructions_from_the_cache() -> None:
    usage = turn_usage(instructions="x" * 40, input="y" * 8, said="", turn=2, model="fake-fast")
    # 2 uncached input tokens at $0.50 and 10 cached ones at $0.05, per million.
    assert (usage.input_tokens, usage.cached_input_tokens, usage.output_tokens) == (12, 10, 0)
    assert usage.cost_usd == Decimal("0.0000015")


@pytest.mark.asyncio
async def test_a_known_script_reports_known_usage() -> None:
    engine = FakeEngine(FakeScript(default=(Say("Looks good."), Say("Ship it."))), time_scale=0)
    turns = await play(engine, "Review the merge.", "And now?")
    ended = [events[-1] for events in turns]
    instructions = 30  # len("Review Acme's change for Dana.")
    first = Usage(
        input_tokens=12,  # ceil((30 + 17) / 4)
        output_tokens=5,  # ceil(len("Looks good.Ship it.") / 4)
        model="fake-balanced",
        cost_usd=Decimal("0.000064"),  # (12 * 2 + 5 * 8) / 1e6
    )
    second = Usage(
        input_tokens=10,  # ceil((30 + 8) / 4)
        output_tokens=5,
        cached_input_tokens=8,  # ceil(30 / 4)
        model="fake-balanced",
        cost_usd=Decimal("0.0000456"),  # (2 * 2 + 8 * 0.2 + 5 * 8) / 1e6
    )
    assert [getattr(event, "usage", None) for event in ended] == [first, second]
    assert len(SPEC.instructions) == instructions


@pytest.mark.asyncio
async def test_a_silent_turn_reports_its_input_only() -> None:
    [events] = await play(FakeScript(default=(Silent(),)), "Review the merge.")
    assert ended(events).usage.output_tokens == 0
