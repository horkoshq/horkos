"""A role file's front matter: its shape, every key's rule, and where each problem is placed."""

from pathlib import PurePath

import pytest

from horkos.templates import FrontMatter, split_role
from tests.templates.rooms import posix

SHOWN = PurePath("roles/reviewer.md")
GOOD = """\
---
# A comment is fine.
title: Reviewer
summary: Reviews each unit at its commit.
suggested_preset: deep
reviews: true
---

## Mission
"""


def problems(text: str) -> list[str]:
    return [posix(str(problem)) for problem in split_role(text, SHOWN).problems]


def with_line(key: str, line: str) -> str:
    """GOOD with the line for `key` replaced, or removed when `line` is empty."""
    kept = [each for each in GOOD.split("\n") if not each.startswith(f"{key}:")]
    index = next(i for i, each in enumerate(GOOD.split("\n")) if each.startswith(f"{key}:"))
    if line:
        kept.insert(index, line)
    return "\n".join(kept)


def test_a_valid_front_matter_and_its_body() -> None:
    split = split_role(GOOD, SHOWN)
    assert split.problems == ()
    assert split.front_matter == FrontMatter(
        "Reviewer", "Reviews each unit at its commit.", "deep", reviews=True
    )
    assert split.body == "\n## Mission\n"
    assert split.body_line == 8


def test_a_file_with_no_front_matter() -> None:
    split = split_role("## Mission\n", SHOWN)
    assert split.front_matter is None
    assert split.body == "## Mission\n"
    assert problems("## Mission\n") == [
        "roles/reviewer.md:1:1: A role file starts with front matter: a line of ---, then YAML, "
        "then ---. Add title, summary, suggested_preset and reviews between two --- lines."
    ]


def test_front_matter_that_never_closes() -> None:
    assert problems("---\ntitle: Reviewer\n") == [
        "roles/reviewer.md:1:1: The front matter opened on line 1 is never closed. "
        "Close it with a line of --- before the body."
    ]


def test_a_yaml_error_is_placed_at_its_line_in_the_file() -> None:
    (problem,) = split_role("---\ntitle: Reviewer\n  bad: [\n---\n", SHOWN).problems
    assert (problem.code, posix(str(problem.source))) == ("yaml_syntax", "roles/reviewer.md:3:6")


def test_a_duplicate_key_names_the_file_lines() -> None:
    assert problems("---\ntitle: a\ntitle: b\n---\n") == [
        "roles/reviewer.md:3:1: title: This key is set twice, on lines 2 and 3. Keep one of them."
    ]


def test_front_matter_that_is_not_a_mapping() -> None:
    assert problems("---\n- a list\n---\n") == [
        "roles/reviewer.md:2:1: The front matter must be a mapping of title, summary, "
        "suggested_preset, reviews."
    ]


def test_an_unknown_key_is_placed_at_the_key() -> None:
    text = GOOD.replace("reviews: true\n", "reviews: true\nowner: dana\n")
    assert problems(text) == [
        "roles/reviewer.md:7:1: owner: owner isn't a front matter key. The keys are title, "
        "summary, suggested_preset, reviews. Remove it."
    ]


def test_a_missing_key() -> None:
    assert problems(with_line("reviews", "")) == [
        "roles/reviewer.md:2:1: reviews: The front matter has no reviews. "
        "Add reviews: true for a role whose job is reviewing, else false."
    ]


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("title: 7", "3:8: title: title must be text: a job title, such as Reviewer."),
        ("title: '  '", "3:8: title: title must be text: a job title, such as Reviewer."),
        (f"title: {'T' * 61}", "3:8: title: The title is 61 characters, over 60."),
    ],
)
def test_title_rules(line: str, expected: str) -> None:
    assert problems(with_line("title", line)) == [f"roles/reviewer.md:{expected}"]


def test_a_summary_over_120_characters() -> None:
    summary = "A" * 120 + "."
    assert problems(with_line("summary", f"summary: {summary}")) == [
        "roles/reviewer.md:4:10: summary: The summary is 121 characters, over 120. "
        "Say what this agent does for the team, shorter."
    ]


@pytest.mark.parametrize("summary", ["No full stop", "Two. Sentences here.", "'One\\n line.'"])
def test_a_summary_is_one_sentence(summary: str) -> None:
    assert problems(with_line("summary", f'summary: "{summary}"'.replace("'", ""))) == [
        "roles/reviewer.md:4:10: summary: The summary must be one sentence. End it in a full stop."
    ]


def test_an_unknown_preset() -> None:
    assert problems(with_line("suggested_preset", "suggested_preset: careful")) == [
        "roles/reviewer.md:5:19: suggested_preset: careful isn't a preset. "
        "Use fast, balanced or deep."
    ]


@pytest.mark.parametrize("value", ["yes", "'true'", "1"])
def test_reviews_is_true_or_false(value: str) -> None:
    assert problems(with_line("reviews", f"reviews: {value}")) == [
        "roles/reviewer.md:6:10: reviews: Write true or false."
    ]
