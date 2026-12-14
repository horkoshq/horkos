"""The migration registry's shape, and the whole path from version 1 to 3 with fake versions."""

from pathlib import Path

import pytest

from horkos.config import (
    CURRENT_VERSION,
    MIGRATIONS,
    ConfigDocument,
    KeyPath,
    Migration,
    check_registry,
    get_value,
    migrate,
    plan,
)
from tests.config.migrations.fakes import FAKE_MIGRATIONS, V1, V3


def step(from_version: int, description: str = "Rename a to b") -> Migration:
    return Migration(from_version, description, lambda _: None)


def test_the_registry_runs_from_1_to_the_current_version() -> None:
    check_registry(MIGRATIONS, CURRENT_VERSION)
    assert [each.from_version for each in MIGRATIONS] == list(range(1, CURRENT_VERSION))


def test_each_migration_has_its_own_file() -> None:
    folder = Path(__file__).resolve().parents[3] / "src" / "horkos" / "config" / "migrations"
    steps = sorted(each.stem for each in folder.glob("v*_to_v*.py"))
    assert steps == [f"v{each.from_version}_to_v{each.to_version}" for each in MIGRATIONS]


@pytest.mark.parametrize(
    ("registry", "current"),
    [
        ((step(2),), 3),
        ((step(1), step(3)), 4),
        ((step(1), step(1)), 3),
        ((step(2), step(1)), 3),
        ((step(1),), 3),
        ((step(1), step(2)), 2),
    ],
    ids=["not from 1", "a gap", "a repeat", "out of order", "short", "too long"],
)
def test_a_registry_with_a_gap_or_a_repeat_is_refused(
    registry: tuple[Migration, ...], current: int
) -> None:
    with pytest.raises(ValueError, match="one from each version before"):
        check_registry(registry, current)


@pytest.mark.parametrize("description", ["", "Rename a to b.", "Rename a\nto b"])
def test_a_description_is_one_plain_line(description: str) -> None:
    with pytest.raises(ValueError, match="one-line description"):
        check_registry((step(1, description),), 2)


def test_a_migration_produces_the_next_version() -> None:
    assert step(4).to_version == 5


def test_plan_takes_the_steps_from_a_files_version() -> None:
    assert plan(1, FAKE_MIGRATIONS) == FAKE_MIGRATIONS
    assert plan(2, FAKE_MIGRATIONS) == FAKE_MIGRATIONS[1:]
    assert plan(3, FAKE_MIGRATIONS) == ()
    assert plan(1) == MIGRATIONS
    assert plan(2) == ()


def test_migrate_runs_each_step_in_order_and_sets_the_version_after_each(tmp_path: Path) -> None:
    (tmp_path / "horkos.yaml").write_text(V1, encoding="utf-8", newline="")
    document = ConfigDocument.load(tmp_path / "horkos.yaml")
    seen: list[object] = []

    def watch(each: Migration) -> Migration:
        def apply(document: ConfigDocument) -> None:
            seen.append(get_value(document, KeyPath.parse("version")))
            each.apply(document)

        return Migration(each.from_version, each.description, apply)

    ran = migrate(document, tuple(watch(each) for each in FAKE_MIGRATIONS))
    assert [each.from_version for each in ran] == [1, 2]
    assert seen == [1, 2]
    assert document.text() == V3
    assert document.original == V1  # Nothing is written.
    assert (tmp_path / "horkos.yaml").read_text(encoding="utf-8") == V1


def test_migrate_from_the_middle(tmp_path: Path) -> None:
    v2 = V1.replace("version: 1", "version: 2").replace("sign_in:", "auth:")
    (tmp_path / "horkos.yaml").write_text(v2, encoding="utf-8", newline="")
    document = ConfigDocument.load(tmp_path / "horkos.yaml")
    assert migrate(document, FAKE_MIGRATIONS) == FAKE_MIGRATIONS[1:]
    assert document.text() == V3


def test_a_current_file_is_left_alone(tmp_path: Path) -> None:
    (tmp_path / "horkos.yaml").write_text(V3, encoding="utf-8", newline="")
    document = ConfigDocument.load(tmp_path / "horkos.yaml")
    assert migrate(document, FAKE_MIGRATIONS) == ()
    assert document.text() == V3
