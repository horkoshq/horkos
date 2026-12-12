import pytest

from horkos.config import PathsSection
from tests.config.examples import errors


def test_the_state_folder_is_unset_by_default() -> None:
    assert PathsSection(checkout="~/code/acme").state is None


@pytest.mark.parametrize(
    "path", ["~/code/acme", "/srv/acme", "code/acme", "C:\\code\\acme", "~", "\\\\server\\acme"]
)
def test_a_local_path_is_checked_for_shape_only(path: str) -> None:
    paths = PathsSection(checkout=path, state=path)
    assert (paths.checkout, paths.state) == (path, path)


def test_the_checkout_is_required() -> None:
    assert errors(PathsSection, {}) == [("checkout", "Field required")]


def test_a_local_path_is_not_empty() -> None:
    assert errors(PathsSection, {"checkout": "  ", "state": ""}) == [
        ("checkout", "String should have at least 1 character"),
        ("state", "String should have at least 1 character"),
    ]
