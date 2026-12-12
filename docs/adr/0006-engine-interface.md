---
title: "ADR-0006: A provider-neutral async engine interface"
description: "Every engine implements one async interface of plain values: sessions stream events that end with exactly one final event, failures are events in provider-neutral kinds, and the engine drives tool calls."
status: Accepted
date: 2026-12-12
---

# ADR-0006: A provider-neutral async engine interface

**Status:** Accepted. **Date:** 12 Dec 2026.

## Context and problem

An engine runs an agent's session. Horkos plans four: Claude Code on a subscription sign-in (P1.8) and on an API key (P1.9), Managed Agents (P1.10) and a scripted fake (P0.9-2). Engines for other models come after 1.0 (P6.1). The room's asks, queues, reviews and GO must work the same on each, and the retry logic (P1.11-5), pausing all agents (P1.11-4) and the "capped to medium" report (P1.11-6) need the same answers from every engine. The question is what one interface every engine implements, and how to prove an engine keeps it.

## Decision drivers

- The room never branches on the engine: one set of types, outcomes and error kinds.
- Engines stream, run for minutes, call tools and must stop on demand.
- A turn's outcome is always known: no lost failure, no hang the room can't see.
- Engines stay independent of `horkos.yaml` and of each other, testable with values written by hand.
- Third parties can write an engine and prove it correct without reading Horkos's code.

## Options considered

### Synchronous calls, a thread per session

- Good: simple to write against a blocking SDK.
- Bad: interrupting a blocked thread is unreliable, and the room runs many sessions with streaming output. Both SDKs below are async already.

### Async, with the room submitting tool results

- Good: maps one to one onto Managed Agents, whose client posts `user.custom_tool_result`.
- Bad: every engine needs a pending-call state machine the room must drive correctly: a result never sent hangs the turn, a result sent twice or to the wrong call breaks it. That burden lands in the room, once per engine.

### Async, with the engine driving tool calls (chosen)

- Good: the room passes one `ToolHandler` per turn and answers each await. Pairing, ordering, unknown tools and raising handlers are the engine's job, in one helper, `call_tool()`, and the contract suite checks them.
- Bad: an engine whose provider wants results submitted (Managed Agents) runs the await loop itself. That's a few lines in that engine, not a burden on every caller.

## Decision

Chosen: an async interface of protocols and frozen plain values, in the standard library only, where the engine drives tool calls and every turn ends with exactly one final event.

- **Async over sync.** `start()`, `interrupt()` and `stop()` are coroutines, and `turn()` returns an async iterator with `aclose()`. Cancellation is how asyncio stops work, so engines must let `CancelledError` through.
- **Exactly one final event; failures are events.** Each turn ends with `TurnEnded` or `TurnFailed`, as its last event, and an engine problem never escapes as an exception. The room and P1.11-5 read one outcome per turn from one place. Misuse (`SessionBusy`, `SessionClosed`, `SpecRefused`) is raised, since retrying can't fix it. `start()` raises `StartFailed`, which carries the same `EngineError`, because a session that doesn't exist has no stream to end.
- **Provider-neutral errors and usage.** Eight error kinds, chosen by what the room does next: sign in again, wait, retry or give up. The engine sets `retryable`, since only it knows. `Usage` has four numbers, a model and a `Decimal` cost or None, so totals across engines add up. No type, field or kind names a provider.
- **Effort optional.** `SessionSpec.effort` may be None. An engine with no levels refuses one with `SpecRefused`. An engine that lowers it reports the real level in `applied` and a `Notice`.
- **The contract suite ships in the package**, as `horkos.engines.contract`, so a third-party engine runs the same rules as Horkos's own. Each rule is one test whose docstring states it, run in its own event loop under a timeout, with pytest as its only need. A reference engine passes it, and broken variants of it each fail exactly the rule they break.

### How the planned engines map onto it

- **Claude Code, through the Agent SDK** (P1.8, P1.9). `ClaudeSDKClient` keeps one session across turns: `start()` connects it with `system_prompt`, `model`, `effort`, `cwd` and `resume` from the spec, and a `session_id` set up front, so `id` is known at once. Spec tools become one in-process SDK MCP server (`create_sdk_mcp_server`), whose tool functions call `call_tool()`. Partial messages (`include_partial_messages`) give `TextDelta`, `AssistantMessage` gives `MessageDone`, and `ResultMessage` gives `TurnEnded`: `success` is completed, `error_max_turns` and `error_max_budget_usd` are limit. `interrupt()` maps onto `client.interrupt()`. The SDK's input tokens exclude cache reads, so the engine adds `cache_read_input_tokens` and `cache_creation_input_tokens` to `input_tokens`, and reports `total_cost_usd` as the cost, or None on a subscription. `AssistantMessage.error` values map onto the kinds: `authentication_failed` and `billing_error` to auth_expired, `rate_limit` to rate_limited, `server_error` to overloaded; `CLIConnectionError` and `ProcessError` are crashed.
- **Managed Agents** (P1.10). `start()` creates a session from an agent with `agent_with_overrides` for model, effort, system and tools, or keeps the id in `resume_from`, since a session is continued by sending to it. A turn posts `user.message` after opening the event stream. Spec tools are `custom` tools: on `agent.custom_tool_use`, the engine emits `ToolCallStarted`, awaits `call_tool()`, posts `user.custom_tool_result` and emits `ToolCallFinished`. `session.status_idle` with `end_turn` ends the turn; an interrupt (`user.interrupt`) also idles with `end_turn`, so the engine marks the turn interrupted itself. `budget_reached` is limit. Usage is cumulative per session, so the engine reports each turn's difference. Managed Agents gives `list_cost` as a list-price estimate, which the engine reports as the cost. `session.error` and HTTP errors map onto the kinds: `authentication_error` to auth_expired, `rate_limit_error` to rate_limited, `overloaded_error` to overloaded, `timeout_error` to timeout, `invalid_request_error` to invalid_request. `stop()` interrupts, then archives the session.
- **A non-Claude engine** (P6.1) needs a model API that streams text and calls tools with JSON Schema input: nothing else here is Claude's. It maps its own errors onto the eight kinds, reports `has_efforts` false if its model has no levels, and declares any scenario it can't provoke unsupported, with a reason.

## Consequences

- Good: the room has one code path for every engine, and a new engine is proven by the same suite.
- Good: engines are plain classes with no Horkos base class, testable without config or network.
- Bad: each engine owns the translation from its provider's messages, including the gaps above: Managed Agents' interrupt and cumulative usage, the Agent SDK's cache token split. The suite catches a wrong translation only where a harness can provoke it.
- Bad: a failed turn reports no usage, though it may have used tokens. If P1.11-6 needs it, `TurnFailed` gains an optional usage field.
- Watch: a provider feature the room needs that no event can carry, such as a tool call the user must approve, means a new event type and a new ADR.

## Links

- [Engines reference](../reference/engines.md), with every rule of the suite.
- [Fake engine](../reference/fake-engine.md), the first engine built on this interface.
- [Agent SDK, Python reference](https://code.claude.com/docs/en/agent-sdk/python), checked 12 Dec 2026.
- [Agent SDK, sessions](https://code.claude.com/docs/en/agent-sdk/sessions), checked 12 Dec 2026.
- [Managed Agents, sessions](https://platform.claude.com/docs/en/managed-agents/sessions), checked 12 Dec 2026.
- [Managed Agents, events and streaming](https://platform.claude.com/docs/en/managed-agents/events-and-streaming), checked 12 Dec 2026.
- [Managed Agents, tools](https://platform.claude.com/docs/en/managed-agents/tools), checked 12 Dec 2026.
- [Managed Agents, session observability](https://platform.claude.com/docs/en/managed-agents/session-observability), checked 12 Dec 2026.
- [Claude API errors](https://platform.claude.com/docs/en/api/errors), checked 12 Dec 2026.
- [asyncio: coroutines and tasks](https://docs.python.org/3.12/library/asyncio-task.html), checked 12 Dec 2026.
