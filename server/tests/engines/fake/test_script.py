from collections import Counter

import pytest

from horkos.engines.fake import DEFAULT_REPLY, CallTool, FakeScript, Match, Rule, Say, Silent

HELLO = (Say("Hello."),)
BYE = (Say("Bye."),)


def choose(
    script: FakeScript,
    text: str = "hi",
    *,
    agent: str = "reviewer",
    turn: int = 1,
    fired: Counter[int] | None = None,
) -> object:
    return script.choose(Counter() if fired is None else fired, agent=agent, text=text, turn=turn)


def test_the_first_rule_that_matches_wins() -> None:
    script = FakeScript(rules=(Rule(then=HELLO), Rule(then=BYE)))
    assert choose(script) == HELLO


def test_a_rule_that_doesnt_match_is_passed_over() -> None:
    script = FakeScript(rules=(Rule(when=Match(agent="builder"), then=HELLO), Rule(then=BYE)))
    assert choose(script) == BYE


def test_the_default_runs_when_no_rule_matches() -> None:
    script = FakeScript(rules=(Rule(when=Match(turn=2), then=HELLO),), default=BYE)
    assert choose(script) == BYE


def test_the_default_says_what_it_received() -> None:
    assert FakeScript().default == DEFAULT_REPLY
    assert (Say("(fake) {agent} received: {input:.80}"),) == DEFAULT_REPLY


def test_a_rule_with_times_is_used_up() -> None:
    script = FakeScript(rules=(Rule(then=HELLO, times=2),), default=BYE)
    fired: Counter[int] = Counter()
    chosen = [choose(script, fired=fired) for _ in range(3)]
    assert chosen == [HELLO, HELLO, BYE]
    assert fired == Counter({0: 2})


def test_a_used_up_rule_lets_the_next_one_run() -> None:
    script = FakeScript(rules=(Rule(then=HELLO, times=1), Rule(then=BYE)))
    fired: Counter[int] = Counter()
    assert [choose(script, fired=fired) for _ in range(2)] == [HELLO, BYE]


@pytest.mark.parametrize(
    ("match", "holds"),
    [
        (Match(), True),
        (Match(agent="reviewer"), True),
        (Match(agent="builder"), False),
        (Match(agent=("builder", "reviewer")), True),
        (Match(agent=("builder", "lead")), False),
        (Match(text_contains="REVIEW"), True),
        (Match(text_contains="deploy"), False),
        (Match(text_matches=r"^Please \w+"), True),
        (Match(text_matches=r"^review"), False),
        (Match(text_matches=r"(?i)^please"), True),
        (Match(turn=2), True),
        (Match(turn=1), False),
        (Match(agent="reviewer", text_contains="review", turn=2), True),
        (Match(agent="reviewer", text_contains="review", turn=3), False),
    ],
)
def test_every_field_set_must_hold(match: Match, holds: bool) -> None:
    assert match.holds(agent="reviewer", text="Please review the change.", turn=2) is holds


@pytest.mark.parametrize(
    ("make", "message"),
    [
        (lambda: Match(agent="two words"), "agent 'two words' has whitespace"),
        (lambda: Match(agent=("reviewer", 3)), "agent must be a string, got an int."),  # pyright: ignore[reportArgumentType]
        (lambda: Match(text_contains=""), "text_contains must not be empty."),
        (lambda: Match(text_matches="("), "text_matches isn't a regular expression: missing )"),
        (lambda: Match(turn=0), "turn counts from 1, got 0."),
        (lambda: Match(turn=True), "turn must be an int, got a bool."),
        (lambda: Rule(then=()), "then must hold at least one action."),
        (lambda: Rule(then=[Silent()]), "then must be a tuple, got a list."),  # pyright: ignore[reportArgumentType]
        (lambda: Rule(then=("say hi",)), "Each action in then must be a Say or"),  # pyright: ignore[reportArgumentType]
        (lambda: Rule(then=HELLO, times=0), "times must be 1 or more, got 0."),
        (lambda: Rule(when="any", then=HELLO), "when must be a Match, got a str."),  # pyright: ignore[reportArgumentType]
        (lambda: FakeScript(rules=[Rule(then=HELLO)]), "rules must be a tuple, got a list."),  # pyright: ignore[reportArgumentType]
        (lambda: FakeScript(rules=(HELLO,)), "Each rule must be a Rule, got a tuple."),  # pyright: ignore[reportArgumentType]
        (lambda: FakeScript(default=()), "default must hold at least one action."),
    ],
)
def test_a_bad_script_is_refused_when_made(make: object, message: str) -> None:
    with pytest.raises((ValueError, TypeError)) as raised:
        make()  # pyright: ignore[reportCallIssue]
    assert message in str(raised.value)


def test_tool_names_lists_each_called_tool_once() -> None:
    script = FakeScript(
        rules=(Rule(then=(CallTool("lookup"), Say("x"), CallTool("search"))),),
        default=(CallTool("lookup"), CallTool("answer")),
    )
    assert script.tool_names == ("lookup", "search", "answer")
