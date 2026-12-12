"""usage.py: Usage's checks, and adding usages up."""

from decimal import Decimal
from typing import Any

import pytest

from horkos.engines import Usage


def usage(**fields: Any) -> Usage:
    values: dict[str, Any] = {"input_tokens": 10, "output_tokens": 5, "model": "acme-large"}
    return Usage(**(values | fields))


def test_zero_is_the_default() -> None:
    assert Usage().is_zero
    assert not usage().is_zero


@pytest.mark.parametrize(
    ("fields", "problem", "message"),
    [
        ({"input_tokens": -1}, ValueError, "input_tokens must be 0 or more"),
        ({"output_tokens": 1.0}, TypeError, "output_tokens must be an int"),
        ({"cached_input_tokens": True}, TypeError, "cached_input_tokens must be an int"),
        ({"cached_input_tokens": 11}, ValueError, "can't be more than input_tokens"),
        ({"model": "acme large"}, ValueError, "whitespace"),
        ({"cost_usd": 0.5}, TypeError, "cost_usd must be a Decimal"),
        ({"cost_usd": Decimal(-1)}, ValueError, "cost_usd must be 0 or more"),
        ({"cost_usd": Decimal("NaN")}, ValueError, "cost_usd must be 0 or more"),
    ],
)
def test_a_bad_usage_is_refused(
    fields: dict[str, Any], problem: type[Exception], message: str
) -> None:
    with pytest.raises(problem, match=message):
        usage(**fields)


def test_adding_sums_tokens_and_known_costs() -> None:
    first = usage(cached_input_tokens=4, cost_usd=Decimal("0.01"))
    second = usage(cost_usd=None)
    total = first + second
    assert (total.input_tokens, total.output_tokens, total.cached_input_tokens) == (20, 10, 4)
    assert total.cost_usd == Decimal("0.01")
    assert total.model == "acme-large"


def test_a_sum_with_no_cost_has_none() -> None:
    assert (usage() + usage()).cost_usd is None


def test_zero_adds_nothing_on_either_side() -> None:
    one = usage(cost_usd=Decimal(1))
    assert Usage() + one == one
    assert one + Usage() == one


def test_mixed_models_sum_to_none_whatever_the_order() -> None:
    large, small = usage(), usage(model="acme-small")
    assert (large + small).model is None
    assert ((large + small) + large).model is None
    assert (large + (small + large)).model is None
