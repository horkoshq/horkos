import pytest

from horkos.config import PathsSection
from tests.config.examples import errors


def test_the_state_folder_is_unset_by_default() -> None:
    assert PathsSection().state is None


@pytest.mark.parametrize(
    "path", ["~/code/acme", "/srv/acme", "code/acme", "C:\\code\\acme", "~", "\\\\server\\acme"]
)
def test_a_local_path_is_checked_for_shape_only(path: str) -> None:
    assert PathsSection(state=path).state == path


def test_the_checkout_moved_to_repos() -> None:
    assert errors(PathsSection, {"checkout": "~/code/acme"}) == [
        ("checkout", "Extra inputs are not permitted")
    ]


def test_a_local_path_is_not_empty() -> None:
    assert errors(PathsSection, {"state": "  "}) == [
        ("state", "String should have at least 1 character"),
    ]
