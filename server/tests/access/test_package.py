"""horkos.access loads its heavier parts only when asked, and names what it doesn't have."""

import pytest

import horkos.access


def test_a_name_it_doesnt_have_is_an_attribute_error() -> None:
    with pytest.raises(AttributeError, match="has no attribute 'nothing'"):
        horkos.access.nothing  # noqa: B018  # pyright: ignore[reportAttributeAccessIssue]


def test_every_lazy_name_loads() -> None:
    for name in horkos.access.__all__:
        assert getattr(horkos.access, name) is not None
