"""FakeScript: what a fake engine does in each turn, as an ordered list of Rules and a default.

At the start of each turn, the first rule whose Match holds, and that isn't used up, runs its
actions. When none does, the script's default runs. Exactly one of them runs per turn.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import cast

from horkos.engines.fake.actions import ACTION_TYPES, Action, CallTool, Say
from horkos.engines.values import check_name, check_text, check_type

DEFAULT_REPLY: tuple[Action, ...] = (Say("(fake) {agent} received: {input:.80}"),)
"""What an unscripted turn does: say "(fake) <the agent's id> received: <the first 80
characters of the input>", so a room with no script still works."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Match:
    """When a rule applies. Every field defaults to any, and every field set must hold."""

    agent: str | tuple[str, ...] | None = None
    """The agent's id, or a tuple of ids, any of which matches. None matches every agent."""
    text_contains: str | None = None
    """Text the turn's input must contain, ignoring case."""
    text_matches: str | None = None
    """A regular expression the input must match somewhere, as re.search does: anchor it with
    ^ and $ to match the whole input. It's compiled when the Match is made, so a bad one fails
    then."""
    turn: int | None = None
    """The session's turn number, from 1, counting the turns of a session it resumed."""
    _pattern: re.Pattern[str] | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        agents = self.agent if isinstance(self.agent, tuple) else (self.agent,)
        for agent in agents if self.agent is not None else ():
            check_name("agent", agent)
        if self.text_contains is not None:
            check_text("text_contains", self.text_contains)
        if self.turn is not None:
            check_type("turn", self.turn, int)
            if self.turn < 1:
                raise ValueError(f"turn counts from 1, got {self.turn}.")
        if self.text_matches is not None:
            check_text("text_matches", self.text_matches)
            try:
                pattern = re.compile(self.text_matches)
            except re.error as error:
                raise ValueError(f"text_matches isn't a regular expression: {error}.") from None
            object.__setattr__(self, "_pattern", pattern)

    def holds(self, *, agent: str, text: str, turn: int) -> bool:
        """Whether a turn of `agent`'s, with input `text` and number `turn`, matches."""
        agents = self.agent if isinstance(self.agent, tuple) else (self.agent,)
        return (
            (self.agent is None or agent in agents)
            and (self.text_contains is None or self.text_contains.lower() in text.lower())
            and (self._pattern is None or self._pattern.search(text) is not None)
            and (self.turn is None or self.turn == turn)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """When `when` holds, run `then`, at most `times` turns."""

    when: Match = Match()
    """When the rule applies. Match() applies always."""
    then: tuple[Action, ...]
    """The actions to run, in order. At least one."""
    times: int | None = None
    """How many turns the rule may run before it's used up, counted across every session of
    the engine. None runs it every time it matches."""

    def __post_init__(self) -> None:
        check_type("when", self.when, Match)
        _check_actions("then", self.then)
        if self.times is not None:
            check_type("times", self.times, int)
            if self.times < 1:
                raise ValueError(f"times must be 1 or more, got {self.times}.")


@dataclass(frozen=True, slots=True, kw_only=True)
class FakeScript:
    """A fake engine's whole behaviour: its rules, tried in order, and the default."""

    rules: tuple[Rule, ...] = ()
    """The rules, first first. The first that matches, and isn't used up, runs."""
    default: tuple[Action, ...] = DEFAULT_REPLY
    """The actions of a turn no rule matches. At least one."""

    def __post_init__(self) -> None:
        check_type("rules", self.rules, tuple)
        for rule in self.rules:
            check_type("Each rule", rule, Rule)
        _check_actions("default", self.default)

    def choose(
        self, fired: Counter[int], *, agent: str, text: str, turn: int
    ) -> tuple[Action, ...]:
        """The actions for a turn of `agent`'s, with input `text` and number `turn`. `fired`
        counts the turns each rule ran, by its index: the chosen rule's count goes up by one."""
        for index, rule in enumerate(self.rules):
            used_up = rule.times is not None and fired[index] >= rule.times
            if not used_up and rule.when.holds(agent=agent, text=text, turn=turn):
                fired[index] += 1
                return rule.then
        return self.default

    @property
    def tool_names(self) -> tuple[str, ...]:
        """The name of every tool a CallTool in the script calls, once each, in order."""
        actions = [*(action for rule in self.rules for action in rule.then), *self.default]
        names = [action.name for action in actions if isinstance(action, CallTool)]
        return tuple(dict.fromkeys(names))


def _check_actions(what: str, actions: object) -> None:
    check_type(what, actions, tuple)
    if not actions:
        raise ValueError(f"{what} must hold at least one action.")
    for action in cast(tuple[object, ...], actions):
        check_type(f"Each action in {what}", action, ACTION_TYPES)
