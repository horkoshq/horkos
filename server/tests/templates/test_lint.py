"""The role lint: one test per rule, each breaking a valid library role once."""

import re
from pathlib import PurePath

import pytest

from horkos.config import ConfigLoadError
from horkos.templates import lint_role
from tests.templates.rooms import library_role

SHOWN = PurePath("roles/reviewer.md")
VALID = library_role("reviewer")


def found(text: str) -> list[tuple[str, int, int]]:
    """Each problem as (code, line, column), in file order."""
    problems = ConfigLoadError(lint_role(text, SHOWN)).problems
    return [(p.code, p.source.line, p.source.column) for p in problems if p.source is not None]


def line_of(text: str, start: str) -> int:
    return next(i for i, line in enumerate(text.split("\n"), 1) if line.startswith(start))


def test_a_library_role_has_no_problem() -> None:
    assert lint_role(VALID, SHOWN) == []


def test_the_front_matter_is_checked() -> None:
    text = re.sub(r"^reviews: true$", "reviews: maybe", VALID, flags=re.MULTILINE)
    assert found(text) == [("not_bool", 5, 10)]


def test_too_short() -> None:
    text = "\n".join(VALID.split("\n")[:40]) + "\n"
    assert ("role_length", 1, 1) in found(text)
    (problem,) = [p for p in lint_role(text, SHOWN) if p.code == "role_length"]
    assert problem.message == "The role is 40 lines. A role runs 60 to 180 lines."
    assert problem.fix == "Say more about how the job is done."


def test_too_long() -> None:
    text = VALID.replace("## Your team\n", "## Your team\n" + "More.\n" * 120)
    (problem,) = [p for p in lint_role(text, SHOWN) if p.code == "role_length"]
    assert problem.fix == "Cut what wouldn't change what the agent does."


def test_a_missing_section_is_placed_where_it_belongs() -> None:
    text = VALID.replace("## You never\n\n", "")
    assert found(text) == [("missing_section", line_of(text, "## How you work"), 1)]


def test_a_missing_last_section_is_placed_at_the_end() -> None:
    text = VALID[: VALID.index("## Your team")]
    count = len(text.removesuffix("\n").split("\n"))
    assert ("missing_section", count, 1) in found(text)


def test_sections_out_of_order() -> None:
    own = VALID[VALID.index("## You own") : VALID.index("## You never")]
    text = VALID.replace(own, "").replace("## How you work", own + "## How you work")
    assert found(text) == [("section_order", line_of(text, "## You never"), 1)]


@pytest.mark.parametrize(("mission", "count"), [("One sentence.", 1), ("A. B. C. D.", 4)])
def test_the_mission_is_two_or_three_sentences(mission: str, count: int) -> None:
    old = VALID[VALID.index("## Mission\n") : VALID.index("## You own")]
    text = VALID.replace(old, f"## Mission\n\n{mission}\n\n")
    assert found(text) == [("mission_length", line_of(text, "## Mission"), 1)]
    (problem,) = lint_role(text, SHOWN)
    assert problem.message == f"The mission is {count} sentences. Say it in two or three."


def test_how_you_work_is_numbered() -> None:
    text = re.sub(r"^(\d)\. ", r"- ", VALID, flags=re.MULTILINE)
    assert found(text) == [("no_numbered_steps", line_of(text, "## How you work"), 1)]


def test_definition_of_done_is_a_checklist() -> None:
    text = VALID.replace("- [ ] ", "- ")
    assert found(text) == [("no_checklist", line_of(text, "## Definition of done"), 1)]


def test_your_team_holds_the_team() -> None:
    text = VALID.replace("{{ team }}", "Everyone.")
    assert found(text) == [("no_team", line_of(text, "## Your team"), 1)]


@pytest.mark.parametrize("word", ["TODO", "TBD", "Lorem", "example.com"])
def test_filler(word: str) -> None:
    text = VALID.replace("## Severities\n", f"## Severities\n\nSee {word} here.\n")
    assert found(text) == [("filler", line_of(text, "See "), 5)]


def test_an_unfilled_placeholder_outside_code() -> None:
    text = VALID.replace("## Severities\n", "## Severities\n\nAsk <team lead> first. `<ok>`\n")
    assert found(text) == [("placeholder", line_of(text, "Ask "), 5)]


@pytest.mark.parametrize(
    "line",
    [
        "Use the Bash tool to run it.",
        "Then call the ask_agent tool.",
        "Make a tool call when stuck.",
        "Use mcp__room__ask to ask.",
        "Run send_ask(to=coordinator) when stuck.",
        "Run `Grep` over the code.",
        "Run `ask(to='coordinator')` then.",
        "Run `mcp__room` then.",
    ],
)
def test_tool_names_and_call_syntax(line: str) -> None:
    text = VALID.replace("## Severities\n", f"## Severities\n\n{line}\n")
    assert [code for code, _, _ in found(text)] == ["tool_name"]


def test_tool_words_in_plain_prose_and_fences_pass() -> None:
    extra = (
        "Read the diff, then edit the plan. Use the build tool, `clock_timestamp()` and "
        "now() in SQL.\n\n```\nBash tool\n```\n"
    )
    assert found(VALID.replace("## Severities\n", f"## Severities\n\n{extra}")) == []


def test_em_dash() -> None:
    text = VALID.replace("## Severities\n", "## Severities\n\nOne — two.\n")
    assert found(text) == [("em_dash", line_of(text, "One "), 5)]


def test_variables_are_checked() -> None:
    text = VALID.replace("{{ project.name }}", "{{ project.title }}", 1)
    ((code, _, _),) = found(text)
    assert code == "unknown_variable"
    (problem,) = lint_role(text, SHOWN)
    assert problem.fix == "Did you mean project.name?"


def test_an_unknown_name_far_from_any_variable() -> None:
    text = VALID.replace("{{ project.name }}", "{{ zzz }}", 1)
    (problem,) = lint_role(text, SHOWN)
    assert problem.fix is not None
    assert problem.fix.startswith("Use one of project.name, operator.name,")


def test_a_missing_section_has_no_content_rule() -> None:
    text = VALID.replace("## Definition of done\n", "")
    assert [code for code, _, _ in found(text)] == ["missing_section"]


def test_a_role_with_no_mission_says_only_that() -> None:
    text = VALID.replace("## Mission\n", "")
    assert [code for code, _, _ in found(text)] == ["missing_section"]
