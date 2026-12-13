"""The Manifest: refs, trees and situations, read from a built repo."""

import pytest

from horkos.sample import Manifest, Situation
from horkos.sample.manifest import FORMAT
from tests.sample.fixtures import SampleBuild

MAIN = "refs/heads/main"
CLEAN = Situation("clean", "Nothing changed.", "refs/heads/clean", "refs/heads/clean")
FIRST = Situation("first-build", "Never reviewed.", None, "refs/heads/first")
MANIFEST = Manifest(
    refs={MAIN: "a" * 40, "refs/tags/v1": "b" * 40},
    trees={MAIN: "c" * 40},
    situations=(CLEAN, FIRST),
)


def test_a_situation_is_found_by_name() -> None:
    assert MANIFEST.situation("first-build") is FIRST


def test_an_unknown_situation_names_the_known_ones() -> None:
    with pytest.raises(KeyError, match="no situation called 'moved': there are clean, first"):
        MANIFEST.situation("moved")


def test_sha_and_branches() -> None:
    assert MANIFEST.sha(MAIN) == "a" * 40
    assert MANIFEST.branches == ("main",)


def test_to_json_is_the_golden_file_s_shape() -> None:
    assert MANIFEST.to_json() == {
        "format": FORMAT,
        "refs": {MAIN: "a" * 40, "refs/tags/v1": "b" * 40},
        "trees": {MAIN: "c" * 40},
        "situations": [
            {"name": "clean", "description": "Nothing changed.", "before": "refs/heads/clean",
             "after": "refs/heads/clean"},
            {"name": "first-build", "description": "Never reviewed.", "before": None,
             "after": "refs/heads/first"},
        ],
    }  # fmt: skip


def test_a_built_manifest_has_every_ref_and_each_branch_s_tree(sample_build: SampleBuild) -> None:
    manifest = sample_build.manifest
    assert set(manifest.trees) == {ref for ref in manifest.refs if ref.startswith("refs/heads/")}
    assert "refs/tags/v0.1.0" in manifest.refs
    assert all(len(sha) == 40 for sha in [*manifest.refs.values(), *manifest.trees.values()])
    for situation in manifest.situations:
        assert {situation.before or situation.after, situation.after} <= set(manifest.refs)
