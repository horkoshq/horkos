from horkos.config import ProjectSection
from tests.config.examples import errors


def test_the_project_has_a_name() -> None:
    assert ProjectSection(name=" Acme ").name == "Acme"


def test_the_name_is_required() -> None:
    assert errors(ProjectSection, {}) == [("name", "Field required")]


def test_the_name_is_a_display_name() -> None:
    assert errors(ProjectSection, {"name": "x" * 65}) == [
        ("name", "String should have at most 64 characters")
    ]
