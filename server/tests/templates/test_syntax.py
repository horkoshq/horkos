"""Finding {{ variables }} outside code: names, positions, code, escapes and problems."""

from horkos.templates.syntax import Placeholder, scan


def names(text: str) -> list[tuple[str, int, int]]:
    return [(each.name, each.line, each.column) for each in scan(text).placeholders]


def joined(text: str) -> str:
    """The text with each placeholder written as [name], as rendering would fill it."""
    pieces = scan(text).pieces
    return "".join(each if isinstance(each, str) else f"[{each.name}]" for each in pieces)


def test_a_variable_with_or_without_spaces() -> None:
    assert names("Hi {{ project.name }} and {{agent.id}}.") == [
        ("project.name", 1, 4),
        ("agent.id", 1, 27),
    ]
    assert joined("Hi {{ project.name }}!") == "Hi [project.name]!"


def test_positions_count_from_first_line() -> None:
    text = "One\n\ntwo {{ team }}\n"
    assert scan(text, first_line=7).placeholders == (Placeholder("team", 9, 5),)


def test_backtick_fences_are_left_alone() -> None:
    text = "```yaml\nsha: ${{ github.sha }}\n```\n{{ team }}\n"
    assert names(text) == [("team", 4, 1)]
    assert joined(text) == "```yaml\nsha: ${{ github.sha }}\n```\n[team]\n"


def test_tilde_fences_are_left_alone() -> None:
    text = "~~~~\n{{ not.this }}\n~~~\n{{ still.code }}\n~~~~\nafter {{ team }}\n"
    assert names(text) == [("team", 6, 7)]


def test_a_fence_indented_in_a_list_is_code() -> None:
    text = "1. Run it:\n\n   ```sh\n   echo {{ x }}\n   ```\n2. {{ team }}\n"
    assert names(text) == [("team", 6, 4)]


def test_a_fence_that_never_closes_runs_to_the_end() -> None:
    assert names("{{ team }}\n```\n{{ x }}\nmore {{ y }}\n") == [("team", 1, 1)]


def test_a_backtick_fence_with_a_backtick_in_its_info_is_not_a_fence() -> None:
    assert names("``` a`b\n{{ team }}\n") == [("team", 2, 1)]


def test_a_shorter_or_other_closing_run_does_not_close_a_fence() -> None:
    text = "````\n```\n~~~~\n{{ x }}\n````\n{{ team }}\n"
    assert names(text) == [("team", 6, 1)]


def test_inline_code_is_left_alone() -> None:
    text = "Use `{{ x }}` and ``a ` {{ y }}`` then {{ team }}."
    assert names(text) == [("team", 1, 40)]
    assert joined(text) == "Use `{{ x }}` and ``a ` {{ y }}`` then [team]."


def test_inline_code_may_span_lines_within_a_paragraph() -> None:
    assert names("A `start\n{{ x }} end` {{ team }}") == [("team", 2, 14)]


def test_a_backtick_with_no_partner_before_a_blank_line_is_text() -> None:
    assert names("A ` tick\n\n{{ team }} and `") == [("team", 3, 1)]


def test_an_escape_writes_a_literal_brace_pair() -> None:
    scanned = scan("Write \\{{ name }} for a literal, then {{ team }}.")
    assert scanned.problems == ()
    assert joined("Write \\{{ name }} for a literal.") == "Write {{ name }} for a literal."
    assert names("Write \\{{ name }} then {{ team }}.") == [("team", 1, 24)]


def test_an_escape_inside_code_is_kept_as_written() -> None:
    assert joined("`\\{{ x }}`") == "`\\{{ x }}`"


def test_an_unclosed_brace_pair_is_a_problem_at_its_place() -> None:
    scanned = scan("Line one\nan {{ open\n{{ team }}\n", first_line=5)
    (problem,) = scanned.problems
    assert (problem.code, problem.line, problem.column) == ("unclosed_variable", 6, 4)
    assert problem.message == "This {{ isn't closed."
    assert names("an {{ open\n{{ team }}\n") == [("team", 2, 1)]
    assert scan("an {{ open").problems[0].column == 4


def test_a_brace_pair_with_no_name_is_a_problem() -> None:
    (problem,) = scan("See {{ Not A Name }} here.").problems
    assert (problem.code, problem.line, problem.column) == ("not_a_variable", 1, 5)
    assert problem.message == "{{ Not A Name }} doesn't hold a variable's name."
    assert joined("See {{ Not A Name }} here.") == "See {{ Not A Name }} here."


def test_text_with_no_variables_is_one_piece() -> None:
    assert scan("Plain text.\n").pieces == ("Plain text.\n",)
    assert scan("").pieces == ()
