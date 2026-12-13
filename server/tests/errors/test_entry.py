"""ErrorCode: a code's shape, its page, and the config's codes."""

import pytest

from horkos.errors import config_code
from horkos.errors.entry import ErrorCode, entry


def test_an_entry_has_its_area_anchor_and_link() -> None:
    code, found = entry("state.locked", "Locked", "It's held.", ("A server.",), ("stop it.",))
    assert code == "state.locked"
    assert (found.area, found.anchor) == ("state", "state-locked")
    assert found.docs == "https://horkoshq.github.io/horkos/reference/errors/#state-locked"
    assert (found.owner, found.reserved_for) == ("user", "")


@pytest.mark.parametrize(
    "code", ["State.locked", "state", "state.Locked", "state.locked-", "a.b_c"]
)
def test_a_code_must_be_area_dot_short_name(code: str) -> None:
    with pytest.raises(ValueError, match=r"isn't area\.short-name"):
        ErrorCode(code, "T", "M.", ("C.",), ("f.",))


def test_an_entry_needs_every_part() -> None:
    with pytest.raises(ValueError, match="needs a title, a meaning, causes and fixes"):
        ErrorCode("state.locked", "T", "M.", (), ("f.",))


@pytest.mark.parametrize(
    ("problem", "code"),
    [
        ("reserved_agent_id", "config.reserved-agent-id"),
        ("extra_forbidden", "config.unknown-key"),
        ("literal_error", "config.not-a-choice"),
        ("less_than_equal", "config.out-of-range"),
        ("int_type", "config.wrong-type"),
        ("log_area", "config.log-area"),
        ("something_new", "config.invalid-value"),
    ],
)
def test_a_config_problem_has_its_code(problem: str, code: str) -> None:
    assert config_code(problem) == code
