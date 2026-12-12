"""The capability table: its facts check themselves at import, and the lookups answer from them."""

import ast
import dataclasses
import re
from pathlib import Path

import pytest

from horkos.config import (
    CAPABILITIES,
    ClaudeCodeEngine,
    ExtraModel,
    FakeEngine,
    ManagedAgentsEngine,
    engine_facts,
    has_efforts,
)
from horkos.config.model_choice.capabilities import EVERY_LEVEL
from horkos.config.model_choice.table import (
    Capabilities,
    EngineFacts,
    ModelFacts,
    PresetFacts,
    accepts_model,
    efforts_of,
    find_model,
    known_model_names,
    model_names,
)
from tests.config.model_choice.tables import ANYTHING, SECOND, WITH_EFFORTS, WITHOUT_EFFORTS

PACKAGE = Path(__file__).resolve().parents[3] / "src" / "horkos"
CAPABILITIES_FILE = PACKAGE / "config" / "model_choice" / "capabilities.py"


def test_every_engine_kind_has_its_facts() -> None:
    kinds = {
        model.model_fields["kind"].default
        for model in (ClaudeCodeEngine, FakeEngine, ManagedAgentsEngine)
    }
    assert {engine.kind for engine in CAPABILITIES.engines} == kinds
    for engine in CAPABILITIES.engines:
        names = [preset.name for preset in engine.presets]
        assert names == ["fast", "balanced", "deep"]


def test_the_real_engines_have_sources_and_a_date() -> None:
    for engine in CAPABILITIES.engines:
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", engine.checked)
        if engine.checks:
            assert engine.sources
            assert all(url.startswith("https://") for url in engine.sources)


def test_claude_code_takes_aliases_and_ids() -> None:
    engine = engine_facts(CAPABILITIES, "claude-code")
    assert has_efforts(engine)
    assert engine.efforts == EVERY_LEVEL
    opus = find_model(engine, "opus")
    assert opus is not None
    assert find_model(engine, opus.id) == opus
    assert accepts_model(engine, "sonnet", ())
    assert not accepts_model(engine, "gpt-x", ())


def test_the_fake_engine_checks_nothing() -> None:
    fake = engine_facts(CAPABILITIES, "fake")
    assert not fake.checks
    assert accepts_model(fake, "anything", ())
    assert efforts_of(fake, "anything", ()) is None


def test_the_lookups_answer_from_any_table() -> None:
    assert engine_facts(SECOND, "managed-agents") == WITHOUT_EFFORTS
    assert not has_efforts(WITHOUT_EFFORTS)
    assert has_efforts(ANYTHING)
    assert model_names(WITH_EFFORTS) == ["big", "big-2", "small", "small-2", "plain-2"]
    assert efforts_of(WITH_EFFORTS, "small", ()) == ("low",)
    assert efforts_of(WITH_EFFORTS, "plain-2", ()) == ()
    extra = (ExtraModel(name="new-3", efforts=("high",)),)
    assert accepts_model(WITH_EFFORTS, "new-3", extra)
    assert efforts_of(WITH_EFFORTS, "new-3", extra) == ("high",)
    assert efforts_of(WITH_EFFORTS, "unknown", extra) == ()
    assert known_model_names(SECOND)[:2] == ["big", "big-2"]
    with pytest.raises(KeyError):
        engine_facts(SECOND, "codex")


def test_a_model_is_known_by_its_aliases_then_its_id() -> None:
    assert ModelFacts("big-2", ("big", "b"), ()).names == ("big", "b", "big-2")


BROKEN_ENGINES = {
    "a bad date": {"checked": "12/01/2026"},
    "a source that isn't https": {"sources": ("http://docs.example.com",)},
    "no source": {"sources": ()},
    "a name twice": {"models": (ModelFacts("big-2", ("big",), ()), ModelFacts("big", (), ()))},
    "an effort the engine lacks": {"models": (ModelFacts("big-2", (), ("max",)),)},
    "efforts out of order": {"models": (ModelFacts("big-2", (), ("high", "low")),)},
    "a preset with an unknown model": {
        "presets": (PresetFacts("fast", "huge", "low"),),
    },
    "a preset with an effort its model lacks": {
        "presets": (PresetFacts("fast", "small", "high"),),
    },
    "a preset with no effort on an engine with efforts": {
        "presets": (PresetFacts("fast", "small", None),),
    },
}


@pytest.mark.parametrize("change", BROKEN_ENGINES.values(), ids=list(BROKEN_ENGINES))
def test_a_wrong_engine_fails_at_import(change: dict[str, object]) -> None:
    with pytest.raises(ValueError, match=r"^The capability table is wrong: "):
        dataclasses.replace(WITH_EFFORTS, **change)  # type: ignore[arg-type]


def test_a_preset_with_an_effort_on_an_engine_with_none_fails() -> None:
    with pytest.raises(ValueError, match="its effort"):
        dataclasses.replace(WITHOUT_EFFORTS, presets=(PresetFacts("fast", "flat", "low"),))


def test_a_wrong_table_fails_at_import() -> None:
    with pytest.raises(ValueError, match="listed twice"):
        Capabilities(("fast",), "fast", (ANYTHING, ANYTHING))
    with pytest.raises(ValueError, match="the default preset isn't built in"):
        Capabilities(("fast",), "balanced", ())
    with pytest.raises(ValueError, match="has the presets"):
        Capabilities(("fast", "slow"), "fast", (ANYTHING,))


def test_capabilities_py_is_data_only() -> None:
    tree = ast.parse(CAPABILITIES_FILE.read_text(encoding="utf-8"))
    kinds = {type(node).__name__ for node in tree.body}
    assert kinds <= {"Expr", "ImportFrom", "AnnAssign", "Assign"}
    assert not [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef | ast.Lambda)]
    assert len(CAPABILITIES_FILE.read_text(encoding="utf-8").splitlines()) < 300


def test_no_model_id_is_written_outside_the_table() -> None:
    ids = {model.id for engine in CAPABILITIES.engines for model in engine.models}
    for path in PACKAGE.rglob("*.py"):
        if path != CAPABILITIES_FILE:
            text = path.read_text(encoding="utf-8")
            assert not [each for each in ids if each in text], path


def test_an_engine_is_a_frozen_record() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        WITH_EFFORTS.kind = "other"  # type: ignore[misc]
    assert isinstance(engine_facts(CAPABILITIES, "fake"), EngineFacts)
