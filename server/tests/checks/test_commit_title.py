"""`check_title`, `message_subject` and `first_line`: every rule, passing and failing."""

from dataclasses import replace
from pathlib import Path

import pytest

from horkos.checks.commit_rules import CommitRules, load_rules
from horkos.checks.commit_title import (
    Problem,
    TitleKind,
    Verdict,
    check_title,
    first_line,
    message_subject,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
RULES = load_rules(REPO_ROOT)
TYPES = "feat, fix, docs, refactor, perf, test, build, ci, chore, revert"
SCOPES = "server, web, desktop, docs, adr, design, cli, ci, deps, release"
PR, COMMIT = TitleKind.PR, TitleKind.COMMIT


def with_rules(**changes: bool | int) -> CommitRules:
    return replace(RULES, **changes)


def rules_broken(title: str, rules: CommitRules = RULES, kind: TitleKind = PR) -> list[str]:
    return [problem.rule for problem in check_title(title, rules, kind).problems]


@pytest.mark.parametrize(
    "title",
    [
        "feat: add the queue board",
        "feat(web): add the queue board",
        "fix(server)!: require a token for the terminal endpoint",
        "feat!: drop the old flag",
        "build(deps): bump typer from 0.29.3 to 0.30.0",
        "ci(deps): bump actions/checkout from 7.0.0 to 7.0.1",
        "docs: explain `horkos check commit-title`",
        "refactor: rename the project to Horkos",
        "chore: 2 small fixes to the PR template",
        "  feat: surrounding spaces are trimmed  ",
        "feat: " + "a" * 66,  # Exactly 72 characters.
    ],
)
def test_a_good_title_passes(title: str) -> None:
    verdict = check_title(title, RULES, PR)
    assert verdict == Verdict(title.strip())
    assert verdict.ok


def test_an_unknown_type_lists_the_allowed_ones() -> None:
    verdict = check_title("feature: add it", RULES, PR)
    assert verdict.problems == (Problem("type", f'unknown type "feature"; allowed: {TYPES}'),)
    assert verdict.fixed == "<type>: add it"


def test_a_capitalised_type_is_unknown_and_fixed_in_lowercase() -> None:
    verdict = check_title("Feat: Added stuff.", RULES, PR)
    assert verdict.problems == (
        Problem("type", f'unknown type "Feat" (types are lowercase); allowed: {TYPES}'),
        Problem("lowercase", 'the description starts with a capital "A"; start it in lowercase'),
        Problem("period", "the description ends with a full stop; remove it"),
    )
    assert verdict.fixed == "feat: added stuff"


def test_an_unknown_scope_lists_the_allowed_ones_and_is_dropped_from_the_fix() -> None:
    verdict = check_title("fix(parser): handle empty input", RULES, PR)
    assert verdict.problems == (Problem("scope", f'unknown scope "parser"; allowed: {SCOPES}'),)
    assert verdict.fixed == "fix: handle empty input"


def test_a_capitalised_scope_is_fixed_in_lowercase() -> None:
    verdict = check_title("fix(Web)!: handle empty input", RULES, PR)
    assert verdict.problems == (
        Problem("scope", f'unknown scope "Web" (scopes are lowercase); allowed: {SCOPES}'),
    )
    assert verdict.fixed == "fix(web)!: handle empty input"


def test_an_empty_scope_is_reported() -> None:
    verdict = check_title("fix(): handle empty input", RULES, PR)
    assert verdict.problems == (Problem("scope", f'empty scope "()"; allowed: {SCOPES}'),)


def test_a_required_scope_must_be_given() -> None:
    rules = with_rules(require_scope=True)
    verdict = check_title("fix: handle empty input", rules, PR)
    assert verdict.problems == (Problem("scope", f"missing scope; allowed: {SCOPES}"),)
    assert verdict.fixed == "fix(<scope>): handle empty input"
    assert check_title("fix(nope): x", rules, PR).fixed == "fix(<scope>): x"
    assert check_title("fix(web): handle empty input", rules, PR).ok


def test_a_bang_is_refused_when_the_rules_say_so() -> None:
    rules = with_rules(allow_bang=False)
    verdict = check_title("feat(server)!: require a token", rules, PR)
    assert verdict.problems == (
        Problem(
            "breaking",
            'a "!" is not allowed; mark the change with a BREAKING CHANGE: footer',
        ),
    )
    assert verdict.fixed == "feat(server): require a token"


@pytest.mark.parametrize(
    ("title", "message", "fixed"),
    [
        (
            "Add thing",
            f'missing "<type>: " at the start; allowed types: {TYPES}',
            "<type>: add thing",
        ),
        ("", f'missing "<type>: " at the start; allowed types: {TYPES}', "<type>: <description>"),
        (
            "(web): x",
            f'missing "<type>: " at the start; allowed types: {TYPES}',
            "<type>: (web): x",
        ),
        ("feat add thing", 'missing ": " after "feat"', "feat: add thing"),
        ("feat(web) add thing", 'missing ": " after "feat(web)"', "feat(web): add thing"),
        ("feat! add thing", 'missing ": " after "feat!"', "feat!: add thing"),
        ("feat:add thing", 'missing the space in ": " after "feat"', "feat: add thing"),
        ("feat(web)!:add", 'missing the space in ": " after "feat(web)!"', "feat(web)!: add"),
        ("feat:   add thing", 'use exactly one space in ": " after "feat"', "feat: add thing"),
    ],
)
def test_a_missing_separator_names_what_is_missing(title: str, message: str, fixed: str) -> None:
    verdict = check_title(title, RULES, PR)
    assert verdict.problems[0] == Problem("separator", message)
    assert verdict.fixed == fixed


@pytest.mark.parametrize("title", ["feat:", "feat: ", "feat(web):", "feat:   "])
def test_an_empty_description_is_reported_once(title: str) -> None:
    verdict = check_title(title, RULES, PR)
    assert verdict.problems == (Problem("description", 'empty description after ": "'),)
    assert verdict.fixed.endswith(": <description>")


def test_a_long_header_gives_its_length_and_the_limit() -> None:
    title = "feat: " + "a" * 67  # 73 characters.
    verdict = check_title(title, RULES, PR)
    assert verdict.problems == (Problem("length", "the header is 73 characters; the limit is 72"),)
    assert check_title(title, with_rules(max_length=73), PR).ok


def test_the_length_counts_characters_not_bytes() -> None:
    assert check_title("feat: " + "é" * 66, RULES, PR).ok
    assert rules_broken("feat: " + "é" * 67) == ["length"]


def test_the_problems_come_in_the_documented_order() -> None:
    title = "Feat(nope)!:" + "A" * 70 + "."
    assert rules_broken(title) == ["type", "scope", "separator", "length", "lowercase", "period"]


def test_the_description_rules_can_be_switched_off() -> None:
    rules = with_rules(lowercase_start=False, no_trailing_period=False)
    assert check_title("feat: Add the thing.", rules, PR).ok
    assert check_title("feat: Add the thing.", RULES, PR).fixed == "feat: add the thing"


def test_several_trailing_full_stops_are_all_removed_from_the_fix() -> None:
    assert check_title("fix: wait for it...", RULES, PR).fixed == "fix: wait for it"


def test_a_description_starting_with_a_digit_or_symbol_needs_no_lowercase() -> None:
    assert check_title("fix: 404 page shows the wrong title", RULES, PR).ok
    assert check_title("fix: `--json` drops the summary", RULES, PR).ok


@pytest.mark.parametrize(
    "title",
    [
        "Merge branch 'main' into fix/sort",
        "Merge branches 'a' and 'b'",
        "Merge remote-tracking branch 'origin/main'",
        "Merge tag 'v1.0.0'",
        "Merge commit 'abc1234'",
        'Revert "feat: add the queue board"',
        "fixup! feat: add the queue board",
        "squash! feat: add the queue board",
        "amend! feat: add the queue board",
    ],
)
def test_each_exemption_applies_to_commits_and_never_to_prs(title: str) -> None:
    assert check_title(title, RULES, COMMIT) == Verdict(title, exempt=True)
    pr = check_title(title, RULES, PR)
    assert not pr.exempt
    assert not pr.ok


@pytest.mark.parametrize(
    "title",
    [
        "Merge pull request #3 from a/b",
        "Reverted the queue board",
        "fixup feat: x",
        "Initial commit",
    ],
)
def test_other_messages_are_not_exempt(title: str) -> None:
    verdict = check_title(title, RULES, COMMIT)
    assert not verdict.exempt
    assert not verdict.ok


def test_control_characters_are_removed_before_the_check() -> None:
    verdict = check_title("feat: add \x1b[31mred\x1b[0m‮ text\x07", RULES, PR)
    assert verdict.title == "feat: add [31mred[0m text"
    assert verdict.ok


def test_first_line_skips_blank_lines_and_trims() -> None:
    assert first_line("\n  \n  feat: x  \r\nbody\n") == "feat: x"
    assert first_line("") == ""


def test_message_subject_drops_comments_and_the_scissors_line() -> None:
    message = (
        "# Please enter the commit message for your changes.\n"
        "\n"
        "feat: add the queue board\n"
        "\n"
        "Body text.\n"
        "# ------------------------ >8 ------------------------\n"
        "diff --git a/x b/x\n"
    )
    assert message_subject(message) == "feat: add the queue board"


def test_message_subject_ignores_everything_after_the_scissors() -> None:
    message = "# comment\n# ------------------------ >8 ------------------------\nfeat: x\n"
    assert message_subject(message) == ""


def test_message_subject_uses_the_given_comment_character() -> None:
    message = "; comment\n# not a comment with this character\n"
    assert message_subject(message, ";") == "# not a comment with this character"


def test_message_subject_reads_windows_line_endings() -> None:
    assert message_subject("# c\r\nfix: x\r\n\r\nbody\r\n") == "fix: x"
