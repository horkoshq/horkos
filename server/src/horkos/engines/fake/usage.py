"""The fake engine's usage: token counts worked out from the text, and invented prices.

The numbers are deterministic, so a test can assert them exactly:

- Input tokens are ceil(characters / 4) over the instructions and the turn's input together.
- Output tokens are ceil(characters / 4) over everything the turn said, every message together.
- Cached input tokens are the instructions' tokens, ceil(characters / 4), from the session's
  second turn on, as a provider's prompt cache would serve them.
- The cost is each count times its price in FAKE_PRICES, per million tokens.
"""

import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from horkos.engines.usage import Usage

CHARACTERS_PER_TOKEN: Final = 4
"""How many characters the fake engine counts as one token."""
PER_TOKENS: Final = Decimal(1_000_000)
"""Prices are per this many tokens."""


@dataclass(frozen=True, slots=True, kw_only=True)
class FakePrice:
    """What a million tokens cost on one fake model, in US dollars."""

    input: Decimal
    """A million input tokens that weren't cached."""
    cached_input: Decimal
    """A million input tokens read from the cache."""
    output: Decimal
    """A million output tokens."""


FAKE_PRICES: Final = {
    "fake-fast": FakePrice(input=Decimal("0.50"), cached_input=Decimal("0.05"), output=Decimal(2)),
    "fake-balanced": FakePrice(input=Decimal(2), cached_input=Decimal("0.20"), output=Decimal(8)),
    "fake-deep": FakePrice(input=Decimal(10), cached_input=Decimal(1), output=Decimal(40)),
}
"""The fake engine's prices, by model. These prices are invented: no provider charges them. They
exist so that usage and cost views have something to show without spending anything. fake-fast
is the cheapest and fake-deep the dearest; any other model is priced as fake-balanced."""


def price_for(model: str) -> FakePrice:
    """The price of `model`: its own in FAKE_PRICES, or fake-balanced's for any other model."""
    return FAKE_PRICES.get(model, FAKE_PRICES["fake-balanced"])


def tokens(text: str) -> int:
    """How many tokens the fake engine counts `text` as: ceil(characters / 4)."""
    return math.ceil(len(text) / CHARACTERS_PER_TOKEN)


def turn_usage(*, instructions: str, input: str, said: str, turn: int, model: str) -> Usage:
    """The usage of one turn of a session on `model`: `input` is the turn's input, `said` is
    everything the turn's messages said, joined, and `turn` is its number, from 1."""
    input_tokens = tokens(instructions + input)
    cached = tokens(instructions) if turn > 1 else 0
    output_tokens = tokens(said)
    price = price_for(model)
    cost = (
        (input_tokens - cached) * price.input
        + cached * price.cached_input
        + output_tokens * price.output
    ) / PER_TOKENS
    return Usage(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_input_tokens=cached,
        model=model,
        cost_usd=cost,
    )
