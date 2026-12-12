from horkos.config import OperatorSection
from tests.config.examples import errors


def test_the_operator_has_a_name_and_a_handle() -> None:
    operator = OperatorSection(name="Dana Ortiz", handle="dana")
    assert (operator.name, operator.handle) == ("Dana Ortiz", "dana")


def test_both_fields_are_required() -> None:
    assert errors(OperatorSection, {}) == [("name", "Field required"), ("handle", "Field required")]


def test_the_handle_is_an_identifier() -> None:
    assert errors(OperatorSection, {"name": "Dana Ortiz", "handle": "Dana"}) == [
        (
            "handle",
            "Dana isn't a valid id. Use lowercase letters, digits and single hyphens, "
            "starting with a letter, such as dana or reviewer-2.",
        )
    ]
