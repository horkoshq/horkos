"""Usage: the tokens and cost of a turn, or of a whole session, in plain numbers.

Every engine reports the same four numbers, whatever its provider calls them, so the room can
total and compare usage across engines. Recording usage per model is P1.11-6.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Self

from horkos.engines.values import check_optional_name, check_type

TOKEN_FIELDS = ("input_tokens", "output_tokens", "cached_input_tokens")


@dataclass(frozen=True, slots=True, kw_only=True)
class Usage:
    """Tokens and cost. Usage() is zero, and `a + b` adds two together.

    A sum's model is the model its parts share, or None when they ran on different models: keep
    each turn's Usage to split a total by model. A sum's cost adds the costs that are known, and
    is None only when no part has one.
    """

    input_tokens: int = 0
    """Tokens sent to the model, cached ones included."""
    output_tokens: int = 0
    """Tokens the model wrote."""
    cached_input_tokens: int = 0
    """How many of the input tokens were read from the provider's cache. At most input_tokens."""
    model: str | None = None
    """The model these tokens ran on, as the engine names it. None when unknown or mixed."""
    cost_usd: Decimal | None = None
    """What this cost, in US dollars, when the engine knows. None when there is no per-call
    cost, as on a subscription, or the engine can't tell."""

    def __post_init__(self) -> None:
        for name in TOKEN_FIELDS:
            value: int = getattr(self, name)
            check_type(name, value, int)
            if value < 0:
                raise ValueError(f"{name} must be 0 or more, got {value}.")
        if self.cached_input_tokens > self.input_tokens:
            raise ValueError(
                f"cached_input_tokens ({self.cached_input_tokens}) can't be more than "
                f"input_tokens ({self.input_tokens}): cached tokens are part of the input."
            )
        check_optional_name("model", self.model)
        if self.cost_usd is not None:
            check_type("cost_usd", self.cost_usd, Decimal)
            if not self.cost_usd.is_finite() or self.cost_usd < 0:
                raise ValueError(f"cost_usd must be 0 or more, got {self.cost_usd}.")

    @property
    def is_zero(self) -> bool:
        """True for Usage(): no tokens, no cost and no model. Adding it changes nothing."""
        return self == Usage()

    def __add__(self, other: Self) -> Self:
        if other.is_zero:
            return self
        if self.is_zero:
            return other
        costs = [cost for cost in (self.cost_usd, other.cost_usd) if cost is not None]
        return type(self)(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cached_input_tokens=self.cached_input_tokens + other.cached_input_tokens,
            model=self.model if self.model == other.model else None,
            cost_usd=sum(costs, Decimal(0)) if costs else None,
        )
