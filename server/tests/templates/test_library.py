"""The role library and the examples: every role passes the lint, every copy matches its source,
and every agent of every example renders."""

from pathlib import Path

import pytest

from horkos.config import load_config
from horkos.templates import check_roles, lint_role, render_role, split_role
from tests.templates.rooms import PACKAGE_ROLES

ROOT = Path(__file__).resolve().parents[3]
LIBRARY = ROOT / "templates" / "roles"
EXAMPLES = ROOT / "examples"
PACKAGED = sorted(each.name for each in PACKAGE_ROLES.iterdir() if each.name.endswith(".md"))
CONFIGS = sorted(EXAMPLES.glob("*/horkos.yaml"))
# The sdist ships the tests without the repository around them: the library and the examples
# are only checked from a checkout.
in_checkout = pytest.mark.skipif(not LIBRARY.is_dir(), reason="not run from a checkout")


def test_the_package_ships_thirteen_roles() -> None:
    assert len(PACKAGED) == 13


@pytest.mark.parametrize("name", PACKAGED)
def test_each_packaged_role_passes_the_lint(name: str) -> None:
    text = PACKAGE_ROLES.joinpath(name).read_text(encoding="utf-8")
    assert lint_role(text, Path(name)) == []


@pytest.mark.parametrize("name", PACKAGED)
def test_reviews_is_true_only_for_reviewing_roles(name: str) -> None:
    text = PACKAGE_ROLES.joinpath(name).read_text(encoding="utf-8")
    front = split_role(text, Path(name)).front_matter
    assert front is not None
    reviewing = name.endswith(("reviewer.md", "editor.md")) or name == "fact-checker.md"
    assert front.reviews is reviewing


@in_checkout
def test_the_package_copies_match_the_library() -> None:
    assert sorted(each.name for each in LIBRARY.glob("*.md")) == PACKAGED
    for name in PACKAGED:
        packaged = PACKAGE_ROLES.joinpath(name).read_bytes()
        assert packaged == (LIBRARY / name).read_bytes(), name


@in_checkout
def test_there_are_three_examples() -> None:
    assert [config.parent.name for config in CONFIGS] == ["docs-only", "product-team", "solo"]


@in_checkout
@pytest.mark.parametrize("config", CONFIGS, ids=lambda config: config.parent.name)
def test_each_example_is_valid_and_renders_every_agent(config: Path) -> None:
    loaded = load_config(config, environ={}, cwd=config.parent)
    assert check_roles(loaded) == ()
    for agent in loaded.config.agents:
        rendered = render_role(loaded, agent.id)
        assert "{{" not in rendered.body.replace("`${{ github.sha }}`", "")
        assert loaded.config.project.name in rendered.body


@in_checkout
@pytest.mark.parametrize("config", CONFIGS, ids=lambda config: config.parent.name)
def test_example_roles_are_library_copies_unless_they_say_why(config: Path) -> None:
    for role in sorted((config.parent / "roles").glob("*.md")):
        text = role.read_text(encoding="utf-8")
        library = LIBRARY / role.name
        if library.is_file() and library.read_text(encoding="utf-8") == text:
            continue
        assert text.split("\n")[1].startswith("# Differs from the library's"), role


@in_checkout
def test_the_product_team_presets() -> None:
    loaded = load_config(EXAMPLES / "product-team" / "horkos.yaml", environ={})
    roles = loaded.config.models.roles
    presets = {name: choice.preset for name, choice in roles.items()}
    assert presets["reviewer"] == presets["security-reviewer"] == "deep"
    assert presets["accessibility-reviewer"] == "deep"
    assert presets["backend-builder"] == presets["frontend-builder"] == "balanced"
    assert presets["docs-writer"] == "fast"
