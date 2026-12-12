import textwrap
from typing import Any

import pytest
from ruamel.yaml import YAML

from horkos.engines.fake import (
    CallTool,
    Fail,
    FakeScript,
    Match,
    Notify,
    Rule,
    Say,
    ScriptError,
    Silent,
    Wait,
    WorkUntilInterrupted,
    parse_script,
)
from horkos.engines.fake.parse import ScriptProblem, render


def load(text: str) -> object:
    yaml: Any = YAML(typ="safe")
    return yaml.load(textwrap.dedent(text))


EVERY_ACTION = """\
rules:
  - when: {agent: [reviewer, builder], text_contains: review, text_matches: "^go", turn: 2}
    then:
      - say: "Looking at {input}"
      - say: "Line by line"
        chunk: line
      - call: lookup
        arguments: {query: "{input}", limit: 3}
      - call: ping
      - wait: 2
      - wait: 0.5
      - notify: "Slow today."
      - notify: "Very slow today."
        level: warning
      - fail: rate_limited
        message: "Too many requests."
        retryable: true
        retry_after: 5
      - silent
      - work_until_interrupted
      - work_until_interrupted: "Thinking"
    times: 1
  - when: {agent: lead}
    then: [silent]
  - then: [{fail: auth_expired, message: "Signed out."}]
default:
  - say: "Hello."
    chunk: whole
"""


def test_every_action_reads_from_its_yaml_form() -> None:
    assert parse_script(load(EVERY_ACTION)) == FakeScript(
        rules=(
            Rule(
                when=Match(
                    agent=("reviewer", "builder"),
                    text_contains="review",
                    text_matches="^go",
                    turn=2,
                ),
                then=(
                    Say("Looking at {input}"),
                    Say("Line by line", chunk="line"),
                    CallTool("lookup", {"query": "{input}", "limit": 3}),
                    CallTool("ping"),
                    Wait(2),
                    Wait(0.5),
                    Notify("info", "Slow today."),
                    Notify("warning", "Very slow today."),
                    Fail("rate_limited", "Too many requests.", retryable=True, retry_after=5),
                    Silent(),
                    WorkUntilInterrupted(),
                    WorkUntilInterrupted("Thinking"),
                ),
                times=1,
            ),
            Rule(when=Match(agent="lead"), then=(Silent(),)),
            Rule(then=(Fail("auth_expired", "Signed out."),)),
        ),
        default=(Say("Hello.", chunk="whole"),),
    )


@pytest.mark.parametrize("data", [{}, {"rules": []}])
def test_an_empty_script_is_the_default_reply(data: object) -> None:
    assert parse_script(data) == FakeScript()


def problems(text: str) -> list[str]:
    with pytest.raises(ScriptError) as raised:
        parse_script(load(text))
    assert str(raised.value) == "\n".join(map(str, raised.value.problems))
    return [str(problem) for problem in raised.value.problems]


ACTIONS = "say, call, wait, notify, fail, silent or work_until_interrupted"
BAD = [
    ("", ["script: The script is empty: give it rules, a default, or both."]),
    ("- say: hi", ["script: A script must be a mapping of rules, default, not a list."]),
    ("rule: []", ["rule: rule isn't a key here: use rules, default."]),
    ("rules: {then: [silent]}", ["rules: rules must be a list of rules, not a mapping."]),
    ("rules: [silent]", ["rules[0]: A rule must be a mapping of when, then, times, not text."]),
    (
        "rules: [{when: {}}]",
        ["rules[0].then: Give a list of one or more actions here, not nothing."],
    ),
    ("default: []", ["default: Give a list of one or more actions here, not an empty list."]),
    ("default: [shout]", [f"default[0]: shout isn't an action: use {ACTIONS}."]),
    (
        "default: [3]",
        ["default[0]: An action is one word, or a mapping such as say: Hello, not a number."],
    ),
    (
        "default: [{say: hi, wait: 1}]",
        ["default[0]: An action does one thing, but this one names say and wait."],
    ),
    (
        "default: [{shout: hi}]",
        [f"default[0]: shout isn't an action: use {ACTIONS}."],
    ),
    (
        "default: [{say: hi, level: warning}]",
        ["default[0].level: level isn't a key here: use say, chunk."],
    ),
    ("default: [{say: 3}]", ["default[0].say: say takes text, not a number."]),
    (
        "default: [{say: '{who}'}]",
        [
            "default[0].say: {who} isn't a placeholder: use {agent}, {input}, {turn} or "
            "{last_result}, or write {{ and }} for braces."
        ],
    ),
    (
        "default: [{say: hi, chunk: char}]",
        ["default[0].chunk: chunk must be one of word, line, whole, not 'char'."],
    ),
    (
        "default: [{call: lookup, arguments: [1]}]",
        ["default[0].arguments: arguments must be a mapping, not a list."],
    ),
    ("default: [{}]", [f"default[0]: nothing isn't an action: use {ACTIONS}."]),
    ("default: [{wait: soon}]", ["default[0].wait: wait takes a number of seconds, not text."]),
    (
        "default: [{wait: true}]",
        ["default[0].wait: wait takes a number of seconds, not true or false."],
    ),
    ("default: [{wait: -1}]", ["default[0].wait: A wait's seconds must be 0 or more, got -1."]),
    (
        "default: [{notify: hi, level: loud}]",
        ["default[0].level: level must be one of info, warning, not 'loud'."],
    ),
    (
        "default: [{fail: broke, message: x}]",
        [
            "default[0].fail: fail must be one of auth_expired, rate_limited, overloaded, "
            "network, timeout, invalid_request, crashed, unknown, not 'broke'."
        ],
    ),
    (
        "default: [{fail: network}]",
        ["default[0].fail: fail needs a message beside it, for the operator."],
    ),
    (
        "default: [{fail: network, message: x, retryable: yes}]",
        ["default[0].retryable: retryable must be true or false, not text."],
    ),
    (
        "default: [{fail: network, message: x, retry_after: soon}]",
        ["default[0].retry_after: retry_after takes a number of seconds, not text."],
    ),
    (
        "default: [{fail: auth_expired, message: x, retry_after: 1}]",
        ["default[0].fail: retry_after is set, but the error isn't retryable."],
    ),
    (
        "default: [{work_until_interrupted: 3}]",
        ["default[0].work_until_interrupted: work_until_interrupted takes text, not a number."],
    ),
    (
        "rules: [{when: {agent: 3}, then: [silent]}]",
        ["rules[0].when.agent: agent must be an agent's id or a list of them, not a number."],
    ),
    (
        "rules: [{when: {agent: [a, 3]}, then: [silent]}]",
        ["rules[0].when.agent: agent must be an agent's id or a list of them, not a list."],
    ),
    (
        "rules: [{when: {turn: 0}, then: [silent]}]",
        ["rules[0].when.turn: turn counts from 1, not 0."],
    ),
    (
        "rules: [{when: {turn: first}, then: [silent]}]",
        ["rules[0].when.turn: turn must be a whole number from 1, not text."],
    ),
    (
        "rules: [{when: {text_matches: '('}, then: [silent]}]",
        [
            "rules[0].when.text_matches: text_matches isn't a regular expression: missing ), "
            "unterminated subpattern at position 0."
        ],
    ),
    (
        "rules: [{when: {text_contains: 3}, then: [silent]}]",
        ["rules[0].when.text_contains: text_contains must be text, not a number."],
    ),
    (
        "rules: [{when: {txt: a}, then: [silent]}]",
        ["rules[0].when.txt: txt isn't a key here: use agent, text_contains, text_matches, turn."],
    ),
    (
        "rules: [{when: any, then: [silent]}]",
        [
            "rules[0].when: when must be a mapping of agent, text_contains, text_matches, "
            "turn, not text."
        ],
    ),
    (
        "rules: [{then: [silent], times: 0}]",
        ["rules[0].times: times must be a whole number, 1 or more, not 0."],
    ),
]


@pytest.mark.parametrize(("text", "expected"), BAD, ids=[text or "empty" for text, _ in BAD])
def test_a_bad_script_names_each_problems_key_path(text: str, expected: list[str]) -> None:
    assert problems(text) == expected


def test_every_problem_is_found_not_only_the_first() -> None:
    text = """\
    rules:
      - when: {agent: reviewer}
        then: [{say: hi, chunk: char}]
      - then: [shout]
        times: none
    default: [{wait: soon}]
    """
    assert problems(text) == [
        "rules[0].then[0].chunk: chunk must be one of word, line, whole, not 'char'.",
        f"rules[1].then[0]: shout isn't an action: use {ACTIONS}.",
        "rules[1].times: times must be a whole number, 1 or more, not 'none'.",
        "default[0].wait: wait takes a number of seconds, not text.",
    ]


def test_render_writes_a_path_as_an_author_reads_it() -> None:
    assert render(("rules", 2, "then", 0, "say")) == "rules[2].then[0].say"
    assert render(()) == "script"
    assert str(ScriptProblem(("default",), "Bad.")) == "default: Bad."


def test_a_value_yaml_cant_hold_is_named_by_its_type() -> None:
    with pytest.raises(ScriptError, match=r"^default\[0\]\.say: say takes text, not tuple\.$"):
        parse_script({"default": [{"say": ("a",)}]})
