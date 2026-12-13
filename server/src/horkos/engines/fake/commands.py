"""horkos fake run: run one session of a fake engine script, and print what each turn does.

It's how a script author tries a script: one turn per --text, or one per line of standard input,
with a tool handler that answers every tool the script calls. The engine package stays standard
library only: this module, which cli.py imports, is the one place it meets Typer and the CLI.
"""

import asyncio
import contextlib
import dataclasses
import json
import re
import sys
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Annotated, cast

import typer

from horkos.config import ConfigLoadError, read_fake_script
from horkos.config.commands import show_problems
from horkos.engines import (
    EngineEvent,
    MessageDone,
    Notice,
    SessionSpec,
    SpecRefused,
    TextDelta,
    ToolCall,
    ToolCallFinished,
    ToolCallStarted,
    ToolResult,
    ToolSpec,
    TurnEnded,
    TurnInput,
)
from horkos.engines.fake.engine import FakeEngine
from horkos.engines.fake.script import FakeScript
from horkos.output import TRY_AND_TEST, Console, ExitCode, ToneName, command, new_app, tone_item

fake_app = new_app(
    "fake",
    "Try the fake engine, which runs no model and follows a script: run a script's turns and "
    "see each event.",
    no_args_is_help=True,
)

INSTRUCTIONS = "You are {agent}, playing a fake engine script."
"""The session's instructions, which count towards its input tokens."""

Text = Annotated[
    list[str] | None,
    typer.Option(
        "--text",
        help="A turn's input. Repeat it for more turns. Left out, each line "
        "of standard input is a turn, until it ends.",
    ),
]


def script_tools(script: FakeScript) -> tuple[ToolSpec, ...]:
    """A tool for each name the script calls that a tool can have. Others stay undeclared and
    get an error result, as on any engine."""
    tools: list[ToolSpec] = []
    for name in script.tool_names:
        with contextlib.suppress(ValueError):
            description = f"The {name} tool, as the script calls it."
            tools.append(
                ToolSpec(name=name, description=description, input_schema={"type": "object"})
            )
    return tuple(tools)


async def answer_every_tool(call: ToolCall, /) -> ToolResult:
    """The tool handler: every call gets the same plain answer, naming its tool."""
    return ToolResult(content=f"(fake tool) {call.name} was called")


def _plain(value: object) -> object:
    """`value` as JSON can hold it: a Decimal as text, and tuples as lists."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        items = cast(dict[str, object], value)
        return {key: _plain(item) for key, item in items.items()}
    if isinstance(value, list | tuple):
        return [_plain(item) for item in cast(list[object] | tuple[object, ...], value)]
    return value


def event_data(turn: int, event: EngineEvent) -> dict[str, object]:
    """`event` as --json prints it: its turn, its type in snake_case, and its fields."""
    name = re.sub(r"(?<!^)(?=[A-Z])", "_", type(event).__name__).lower()
    fields = cast(dict[str, object], _plain(dataclasses.asdict(event)))
    return {"turn": turn, "event": name, **fields}


def _usage_words(event: TurnEnded) -> str:
    usage = event.usage
    return (
        f"{usage.input_tokens} in ({usage.cached_input_tokens} cached), {usage.output_tokens} "
        f"out, ${usage.cost_usd} on {usage.model}"
    )


LABEL_WIDTH = len("interrupted")
"""Every event line's label is padded to this, so the lines' titles start in one column."""


def _line(out: Console, tone: ToneName, label: str, title: str) -> None:
    out.item(tone_item(tone, label.ljust(LABEL_WIDTH), title=title))


def show(out: Console, turn: int, event: EngineEvent) -> None:
    """Print one event: text as it streams, then a line for each other event."""
    if out.json_mode:
        out.emit(json.dumps(event_data(turn, event), ensure_ascii=True, separators=(",", ":")))
    elif isinstance(event, TextDelta):
        out.stream(event.text)
    elif isinstance(event, MessageDone):
        out.stream("\n" if event.text else "")
    elif isinstance(event, ToolCallStarted):
        arguments = json.dumps(dict(event.call.arguments), ensure_ascii=False)
        _line(out, ToneName.INFO, "tool", f"{event.call.name} {arguments}")
    elif isinstance(event, ToolCallFinished):
        tone = ToneName.DANGER if event.result.is_error else ToneName.GO
        _line(out, tone, "result", event.result.content)
    elif isinstance(event, Notice):
        tone = ToneName.ATTENTION if event.level == "warning" else ToneName.INFO
        _line(out, tone, "notice", event.text)
    elif isinstance(event, TurnEnded):
        tone = ToneName.GO if event.stop_reason == "completed" else ToneName.ATTENTION
        _line(out, tone, event.stop_reason, _usage_words(event))
    else:
        error = event.error
        again = f", retry after {error.retry_after} s" if error.retry_after is not None else ""
        how = "retryable" + again if error.retryable else "not retryable"
        _line(out, ToneName.DANGER, "failed", f"{error.kind}: {error.message} ({how})")


def _inputs(texts: list[str] | None) -> Iterator[str]:
    """Each turn's input: the --text values, or each line of standard input that isn't blank."""
    if texts:
        yield from texts
        return
    for line in sys.stdin:
        if line.strip():
            yield line.rstrip("\n")


async def run(out: Console, engine: FakeEngine, spec: SessionSpec, texts: list[str] | None) -> None:
    """Run one session of `engine`, one turn per input, printing every event."""
    session = await engine.start(spec)
    try:
        for number, text in enumerate(_inputs(texts), start=1):
            if not out.json_mode:
                _line(out, ToneName.QUIET, "turn", f"{number}: {text}")
            stream = session.turn(TurnInput(text=text), answer_every_tool)
            async with contextlib.aclosing(stream):
                async for event in stream:
                    show(out, number, event)
    finally:
        await session.stop()


def run_command(
    out: Console,
    script: Annotated[Path, typer.Argument(help="The script, a YAML file.", show_default=False)],
    agent: Annotated[str, typer.Option(help="The agent's id, for when: agent.")] = "reviewer",
    model: Annotated[
        str, typer.Option(help="The model, for usage and its price.")
    ] = "fake-balanced",
    effort: Annotated[str | None, typer.Option(help="low, medium or high.")] = None,
    time_scale: Annotated[float, typer.Option(min=0, help="0 is instant, 1 natural.")] = 1.0,
    text: Text = None,
) -> None:
    """Read the script, then run one session of it: see the help text below."""
    try:
        loaded = read_fake_script(script, shown_as=script)
    except ConfigLoadError as error:
        show_problems(out, error, what="The script", check=f"horkos fake run {script}")
    engine = FakeEngine(loaded, time_scale=time_scale)
    fix = "check --agent, --model and --effort."
    try:
        spec = SessionSpec(
            agent_id=agent,
            instructions=INSTRUCTIONS.format(agent=agent),
            model=model,
            effort=effort,
            tools=script_tools(loaded),
        )
    except ValueError as error:
        out.fail(str(error), fix, ExitCode.USAGE, error_code="engine.spec-refused")
    try:
        asyncio.run(run(out, engine, spec, text))
    except SpecRefused as error:
        out.fail(str(error), fix, ExitCode.USAGE, error_code=error.code)


command(
    fake_app,
    "run",
    help="Run one session of a fake engine script, one turn per --text, or per line of standard "
    "input, and print each event: text as it streams, tool calls, notices, and how each turn "
    'ended, with its usage. Every tool the script calls answers "(fake tool) <name> was '
    'called". Exits 3 when the script has a problem.',
    group=TRY_AND_TEST,
    description="Run a fake engine script and see each event",
    usage="horkos fake run <script>",
)(run_command)
