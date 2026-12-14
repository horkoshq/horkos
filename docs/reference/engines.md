---
title: Engines
description: "The engine interface: what an engine that runs agents' sessions implements, what each type guarantees, and the contract suite that tests it."
---

# Engines

An engine runs an agent's session: it sends the agent's instructions and each turn's input to a model, streams back what happens, and runs the model's tool calls through the room. Every engine implements one interface, in the `horkos.engines` package, so the room's asks, queues, reviews and GO never depend on which engine runs underneath. An `Engine` is made once per room and starts one `Session` per agent from a `SessionSpec` of plain values. Each `session.turn(...)` streams events: text as it comes, whole messages, tool calls, notices, and exactly one final event, `TurnEnded` or `TurnFailed`. Failures arrive as events, in provider-neutral terms, never as exceptions. [ADR-0006](../adr/0006-engine-interface.md) records why.

The [fake engine](fake-engine.md) is built: it runs no model and follows a script, for tests and demos. No engine for a real model is built yet. The units that build them are P1.8 (Claude Code on a subscription sign-in), P1.9 (Claude Code on an API key), P1.10 (Managed Agents) and, after 1.0, P6.1 (engines for other models). Choosing an engine from `engine.kind` in `horkos.yaml` is P1.11-1.

## One turn with a tool call

```mermaid
sequenceDiagram
    accTitle: One turn with a tool call
    accDescr {
        The room calls turn with the input and its tool handler. The session sends the
        instructions and input to the model, and streams its text back to the room as TextDelta
        and MessageDone. The model calls the lookup tool: the session emits ToolCallStarted,
        awaits the room's handler, which returns a ToolResult, and emits ToolCallFinished. The
        session sends the result to the model, streams its reply as TextDelta and MessageDone,
        and ends the turn with TurnEnded, completed, with its usage.
    }
    participant Room
    participant Session as Session (engine)
    participant Model
    Room->>Session: turn(input, tools)
    Session->>Model: instructions + input
    Model-->>Session: streamed text
    Session-->>Room: TextDelta("Let me ")
    Session-->>Room: MessageDone("Let me check.")
    Model-->>Session: call lookup {query}
    Session-->>Room: ToolCallStarted(call)
    Session->>Room: await tools(call)
    Room-->>Session: ToolResult
    Session-->>Room: ToolCallFinished(id, result)
    Session->>Model: the result
    Model-->>Session: the reply
    Session-->>Room: TextDelta, MessageDone
    Session-->>Room: TurnEnded(completed, usage)
```

The engine drives the tool call: it awaits the handler the room passed to the turn, and the room never submits a result on its own. A handler that raises, or a call to a tool the spec doesn't declare, becomes an error result for the model, and the turn goes on.

## The types

Import every name from `horkos.engines`. Each type is a frozen dataclass with keyword-only fields, checked when it's made, so a bad value fails where it was written.

| Type | What it is, and what it guarantees |
| --- | --- |
| `Engine` | A protocol: `info`, and `async start(spec) -> Session`. Made from the engine's own settings, passed to its constructor; it never reads config, the environment or files. |
| `EngineInfo` | `kind`, and whether the engine `has_efforts`, `can_resume` and `can_interrupt`. The room checks it before using an optional feature. |
| `SessionSpec` | The agent's id, `instructions`, `model`, `effort` (or None), `tools` (unique names), an absolute `working_folder` (or None) and `resume_from` (or None). Plain values, no secrets. |
| `ToolSpec` | A tool's `name` (1 to 64 letters, digits, `_` and `-`), `description` and `input_schema`, always a JSON object schema. |
| `TurnInput` | What a turn says: `text` for now. Attachments (P1.3-2) will be new fields with defaults. |
| `Session` | A protocol: `id`, `applied`, `usage`, `turn(input, tools)`, `async interrupt()` and `async stop()`. |
| `AppliedSettings` | The `model` and `effort` the session really runs at. When they differ from the spec's, the first turn has a `Notice`. |
| `TurnEvents` | What `turn()` returns: an async iterator of events with `aclose()`. An async generator is one. |
| `ToolCall`, `ToolResult` | A call's `id`, `name` and JSON `arguments`; a result's `content`, `is_error` and JSON `data`. |
| `ToolHandler` | A protocol: `async (call) -> ToolResult`. The room's, given to each turn. |
| `call_tool()` | Runs a call through a handler with the rules every engine keeps: unknown tool, raising handler and wrong return type each give an error result. Never catches cancellation. |
| `EngineError` | Why a turn failed: a `kind`, `message`, `retryable`, `retry_after` in seconds (or None) and `detail` for logs. Never a secret. |
| `Usage` | `input_tokens` (cached included), `output_tokens`, `cached_input_tokens`, `model`, and `cost_usd` as a `Decimal` or None. `Usage()` is zero; `a + b` adds. |
| `check_turn()` | Checks one turn's events against the turn rules and returns each `Finding` in words. |

The events, the `EngineEvent` union:

| Event | Meaning |
| --- | --- |
| `TextDelta(text)` | A piece of the reply, as it streams. Never empty. |
| `MessageDone(text)` | One whole message. Its text equals its deltas joined; an engine that can't stream sends it alone. |
| `ToolCallStarted(call)` | The model called a tool; the engine is about to await the handler. |
| `ToolCallFinished(call_id, result)` | The call ended, and `result` goes back to the model. |
| `Notice(level, text)` | Something the operator should see, at `info` or `warning`, such as a lowered effort. |
| `TurnEnded(stop_reason, usage)` | The turn finished: `completed`, `interrupted` by `interrupt()` or `stop()`, or `limit`, the engine's own limit on turns or tokens. |
| `TurnFailed(error)` | The turn couldn't finish. |

The error kinds are `auth_expired`, `rate_limited`, `overloaded`, `network`, `timeout`, `invalid_request`, `crashed` and `unknown`. Each engine maps its provider's errors onto them, and sets `retryable`, since only it knows whether retrying could help. Retries and backoff are P1.11-5.

Four exceptions are raised, never streamed, because retrying can't fix them:

- `SessionBusy`: `turn()` while a turn of the same session runs.
- `SessionClosed`: `turn()` after `stop()`.
- `SpecRefused`: `start()` got a spec this engine can't run, such as an effort when `has_efforts` is false, or a resume id when `can_resume` is false.
- `StartFailed`: `start()` failed because of the engine or its provider, such as an expired sign-in. It carries an `EngineError`, as `TurnFailed` does.

## Writing an engine

- Return a session whose `id` is known at once, from `start()`.
- Raise `SessionClosed` or `SessionBusy` in `turn()` itself, before returning the stream. A turn runs from that call until its stream ends or is closed: free the session even when the stream is closed before its first event. `TurnStream(events, free)` does that for you: it wraps the turn's async generator and calls `free` however the stream ends, which a bare async generator can't do when it's closed before it starts.
- End every turn with exactly one final event, and turn every engine problem into `TurnFailed`. Never catch `asyncio.CancelledError`: a cancelled reader must see it.
- Run each tool call through `call_tool()`, between `ToolCallStarted` and `ToolCallFinished`. Finish every started call before the turn ends, interrupted or not.
- Close every message with `MessageDone`, even one cut short.
- Report each turn's usage on `TurnEnded`, and keep `session.usage` equal to their sum.
- Cancel every task a turn started when its stream closes, and every task the session started when `stop()` returns.

## The rules

The contract suite, `horkos.engines.contract`, checks each rule below with one test. The list is written from the tests' own docstrings by `scripts/engine_rules.py`, so it never drifts from the suite.

--8<-- "docs/reference/engine-rules.md"

## Run the contract suite against an engine

Write a harness that makes your engine provoke each scenario, then subclass `EngineContract` in a test module. A scripted engine is told what to do; a real one is given a prompt or a recorded fixture.

```python
import pytest

from horkos.engines import SessionSpec, ToolSpec, TurnInput
from horkos.engines.contract import EngineContract, EngineHarness, Scenario, ScenarioSetup

LOOKUP = ToolSpec(
    name="lookup",
    description="Look up a word in Acme's glossary.",
    input_schema={"type": "object", "properties": {"query": {"type": "string"}}},
)
PROMPTS = {
    Scenario.TEXT_REPLY: "Say hello to Dana.",
    Scenario.TOOL_CALL: "Look up 'merge' with the lookup tool.",
    Scenario.TOOL_RAISES: "Look up 'merge' with the lookup tool.",
}


class AcmeHarness(EngineHarness):
    @property
    def timeout(self) -> float:
        return 60.0  # A real model is slower than the default of 10 seconds.

    def unsupported(self, scenario: Scenario) -> str | None:
        if scenario not in PROMPTS:
            return "this harness has no prompt or fixture for it yet."
        return None

    async def setup(self, scenario: Scenario) -> ScenarioSetup:
        spec = SessionSpec(
            agent_id="reviewer",
            instructions="You review Acme's changes.",
            model="acme-large",
            tools=(LOOKUP,),
        )
        return ScenarioSetup(engine=AcmeEngine(), spec=spec, input=TurnInput(text=PROMPTS[scenario]))


class TestAcmeEngine(EngineContract):
    @pytest.fixture
    def harness(self) -> EngineHarness:
        return AcmeHarness()
```

Run it with `pytest -v`: every rule appears as a test, and each one the harness can't provoke, or whose feature `info` says the engine lacks, is skipped with the reason. The suite needs pytest and nothing else: each rule runs in its own event loop under the harness's `timeout`, and stops every session it starts, even when it fails.

`ScenarioSetup` also takes `follow_up`, a second turn, which `LONG_TURN` needs (a turn that ends on its own, for after the interrupt) and so does `RESUME` (the turn the resumed session runs). Its `reply_contains` is text the reply must contain: for `RESUME`, what the first turn said; for `TOOL_CALL`, `TOOL_RESULT_TEXT`, when the model repeats tool results.

Each harness must return a new engine from every `setup()` call. Horkos's own tests run the suite against a small reference engine in `server/tests/engines/`, and against 34 broken variants of it, each failing exactly the rule it breaks.

## Changing the interface

A change to any type or rule here needs a new ADR, and every existing engine must still pass the whole suite. See [Engines](../community/contributing.md#engines) in Contributing.
