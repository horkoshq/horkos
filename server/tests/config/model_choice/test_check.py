"""check_choices(): each rule once, through the loader, so each message points at its key's line.

The rules run against the real table and against SECOND, whose managed-agents engine has no
effort levels, so the no-effort paths run on real data.
"""

from pathlib import Path

import pytest

from horkos.config import ModelsSection, using_table
from tests.config.loader.files import MINIMAL, load, problems
from tests.config.model_choice.tables import SECOND

AGENTS = """\
agents:
  - id: reviewer
    role: roles/reviewer.md
"""
BASE = MINIMAL.removesuffix(AGENTS)
"""MINIMAL without its agents, so each test writes its own, then its models."""


def config(agents: str = AGENTS, models: str = "", engine: str = "") -> str:
    return BASE + agents + engine + models


def only(tmp_path: Path, text: str) -> str:
    found = problems(tmp_path, text)
    assert len(found) == 1, found
    return found[0]


def test_a_version_1_file_with_no_models_section_loads_unchanged(tmp_path: Path) -> None:
    loaded = load(tmp_path, MINIMAL)
    assert loaded.config.models == ModelsSection()
    assert loaded.config.models.default.preset == "balanced"
    assert str(loaded.source_of("models.default.preset")) == "default"


def test_an_unknown_preset_lists_those_there_are(tmp_path: Path) -> None:
    text = config(models="models:\n  presets:\n    careful: {model: opus, effort: high}\n")
    text = text.replace("role: roles/reviewer.md\n", "role: roles/reviewer.md\n    preset: turbo\n")
    assert only(tmp_path, text) == (
        "horkos.yaml:12:13: agents[0].preset: There's no preset turbo. The presets are balanced, "
        "careful, deep and fast. Use one of them, or add turbo under models.presets."
    )


def test_a_role_no_agent_follows_lists_the_roles_in_use(tmp_path: Path) -> None:
    text = config(models="models:\n  roles:\n    builder: {preset: deep}\n")
    assert only(tmp_path, text) == (
        "horkos.yaml:14:14: models.roles.builder: No agent follows a role file named builder.md, "
        "so this sets nothing. The roles in use are reviewer. Use one of them, or remove it."
    )


def test_two_role_files_with_one_name_names_both(tmp_path: Path) -> None:
    (tmp_path / "team").mkdir()
    (tmp_path / "team" / "reviewer.md").write_text("You review.\n", encoding="utf-8")
    agents = AGENTS + "  - id: second\n    role: team/reviewer.md\n"
    text = config(agents, models="models:\n  roles:\n    reviewer: {preset: deep}\n")
    assert only(tmp_path, text) == (
        "horkos.yaml:13:11: agents[1].role: Two role files are named reviewer: roles/reviewer.md "
        "and team/reviewer.md, so models.roles.reviewer can't tell which one it means. "
        "Rename one of them."
    )


def test_two_role_files_with_one_name_are_fine_when_no_role_choice_names_it(
    tmp_path: Path,
) -> None:
    (tmp_path / "team").mkdir()
    (tmp_path / "team" / "reviewer.md").write_text("You review.\n", encoding="utf-8")
    load(tmp_path, config(AGENTS + "  - id: second\n    role: team/reviewer.md\n"))


def test_an_unknown_model_mentions_extra_models(tmp_path: Path) -> None:
    text = config(models="models:\n  default: {model: gpt-x}\n")
    assert only(tmp_path, text) == (
        "horkos.yaml:13:20: models.default.model: The claude-code engine doesn't know the model "
        "gpt-x. It knows fable, opus, sonnet, haiku and claude-fable-5-1, among others. For a "
        "model newer than this Horkos, add it under models.extra_models."
    )


def test_an_effort_the_final_model_lacks_names_both_places(tmp_path: Path) -> None:
    text = config(models="models:\n  default: {model: claude-opus-4-6}\n")
    text = text.replace("role: roles/reviewer.md\n", "role: roles/reviewer.md\n    effort: xhigh\n")
    assert only(tmp_path, text) == (
        "horkos.yaml:12:13: agents[0].effort: claude-opus-4-6, the model the default sets at "
        "models.default.model, has no effort level xhigh. It has low, medium, high and max. "
        "Choose one of them here, or set an effort beside the model."
    )


def test_an_inherited_effort_is_reported_where_it_was_set(tmp_path: Path) -> None:
    text = config().replace(
        "role: roles/reviewer.md\n", "role: roles/reviewer.md\n    model: small\n"
    )
    with using_table(SECOND):
        found = only(tmp_path, text + "models:\n  default: {preset: deep}\n")
    assert found == (
        "horkos.yaml:14:21: models.default.preset: small, the model the agent sets at "
        "agents[0].model, has no effort level high. It has low. Choose one of them here, or set "
        "an effort beside the model."
    )


def test_a_model_with_no_effort_levels_refuses_an_effort(tmp_path: Path) -> None:
    text = config(models="models:\n  default: {model: plain-2, effort: low}\n")
    with using_table(SECOND):
        assert only(tmp_path, text) == (
            "horkos.yaml:13:37: models.default.effort: plain-2, the model the default sets at "
            "models.default.model, has no effort levels, so it can't run at low. Remove the "
            "effort, or choose another model."
        )


ON_FLAT = "engine:\n  kind: managed-agents\n"


@pytest.mark.parametrize(
    ("models", "expected"),
    [
        ("models:\n  default: {preset: fast, effort: low}\n", "15:35: models.default.effort"),
        (
            "models:\n  presets:\n    mine: {model: flat, effort: low}\n",
            "16:33: models.presets.mine.effort",
        ),
        (
            "models:\n  extra_models:\n    - {name: new-3, efforts: [low]}\n",
            "16:30: models.extra_models[0].efforts",
        ),
    ],
)
def test_an_effort_on_an_engine_with_no_effort_levels(
    tmp_path: Path, models: str, expected: str
) -> None:
    with using_table(SECOND):
        found = only(tmp_path, config(engine=ON_FLAT, models=models))
    assert found == (
        f"horkos.yaml:{expected}: The managed-agents engine has no effort levels, so no effort "
        "can be set for it. Remove the effort."
    )


def test_an_engine_with_no_effort_levels_takes_a_preset_with_a_model_only(
    tmp_path: Path,
) -> None:
    models = "models:\n  default: {preset: mine}\n  presets:\n    mine: {model: wide-2}\n"
    models += "  extra_models:\n    - {name: new-3, efforts: []}\n"
    with using_table(SECOND):
        loaded = load(tmp_path, config(engine=ON_FLAT, models=models))
    assert loaded.config.models.presets["mine"].effort is None


def test_a_preset_of_yours_needs_an_effort_where_the_engine_has_them(tmp_path: Path) -> None:
    text = config(models="models:\n  presets:\n    careful: {model: opus}\n")
    assert only(tmp_path, text) == (
        "horkos.yaml:14:14: models.presets.careful: The claude-code engine has effort levels, so "
        "a preset needs one for it. Add effort to the preset careful."
    )


def test_a_preset_of_yours_with_an_effort_its_model_lacks(tmp_path: Path) -> None:
    text = config(
        models="models:\n  presets:\n    careful: {model: claude-sonnet-4-6, effort: xhigh}\n"
    )
    assert only(tmp_path, text) == (
        "horkos.yaml:14:49: models.presets.careful.effort: claude-sonnet-4-6, this preset's "
        "model, has no effort level xhigh. It has low, medium, high and max. Choose one of them."
    )


def test_a_preset_of_yours_with_an_unknown_model(tmp_path: Path) -> None:
    text = config(models="models:\n  presets:\n    careful: {model: gpt-x, effort: high}\n")
    assert only(tmp_path, text).startswith(
        "horkos.yaml:14:22: models.presets.careful.model: The claude-code engine doesn't know "
        "the model gpt-x."
    )


def test_an_extra_model_the_table_knows(tmp_path: Path) -> None:
    text = config(models="models:\n  extra_models:\n    - {name: opus, efforts: [low]}\n")
    assert only(tmp_path, text) == (
        "horkos.yaml:14:14: models.extra_models[0].name: The claude-code engine already knows the "
        "model opus. Remove it from models.extra_models."
    )


def test_an_extra_model_can_be_chosen_with_its_efforts(tmp_path: Path) -> None:
    models = "models:\n  default: {model: claude-new-1, effort: high}\n"
    models += "  extra_models:\n    - {name: claude-new-1, efforts: [low, high]}\n"
    loaded = load(tmp_path, config(models=models))
    assert loaded.config.models.default.model == "claude-new-1"


def test_the_fake_engine_checks_no_model_or_effort(tmp_path: Path) -> None:
    models = "models:\n  default: {model: anything, effort: extreme}\n"
    models += "  presets:\n    mine: {model: other}\n"
    load(tmp_path, config(engine="engine:\n  kind: fake\n", models=models))


def test_a_role_choice_reaches_its_agents(tmp_path: Path) -> None:
    models = "models:\n  roles:\n    reviewer: {model: claude-opus-4-6, effort: xhigh}\n"
    assert only(tmp_path, config(models=models)).startswith(
        "horkos.yaml:14:48: models.roles.reviewer.effort: claude-opus-4-6, the model the "
        "reviewer role sets at models.roles.reviewer.model, has no effort level xhigh."
    )
