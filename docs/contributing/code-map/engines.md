---
title: "Code map: engines"
description: "horkos.engines: Engines: what runs an agent's session, behind one interface the room uses for all of them. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# engines

Engines: what runs an agent's session, behind one interface the room uses for all of them.

**Depends on:** config, json_data, output.

**Used by:** cli, config.

**Tests:** [`server/tests/engines/`](https://github.com/horkoshq/horkos/tree/main/server/tests/engines/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`engines/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/__init__.py) | Engines: what runs an agent's session, behind one interface the room uses for all of them. | `ERROR_KINDS`, `EVENT_TYPES`, `FINAL_TYPES`, `NOTICE_LEVELS`, `STOP_REASONS`, `AppliedSettings`, `Engine`, `EngineError` and 31 more | none |
| [`engines/errors.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/errors.py) | How engines fail: EngineError for a turn that couldn't finish, and three exceptions for misuse. | `EngineError`, `SessionBusy`, `SessionClosed`, `SpecRefused`, `StartFailed` | none |
| [`engines/events.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/events.py) | What a turn yields: the EngineEvent union, seven frozen event types. | `TextDelta`, `MessageDone`, `ToolCallStarted`, `ToolCallFinished`, `Notice`, `TurnEnded`, `TurnFailed` | none |
| [`engines/protocol.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/protocol.py) | The interface every engine implements: Engine, which starts sessions, and Session, one agent's running conversation. | `EngineInfo`, `TurnEvents`, `Session`, `Engine` | none |
| [`engines/spec.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/spec.py) | What an engine is told: SessionSpec to start a session, TurnInput for each turn, ToolSpec for each tool, and AppliedSettings, what the engine says it really used. | `ToolSpec`, `TurnInput`, `SessionSpec`, `AppliedSettings` | json_data |
| [`engines/stream.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/stream.py) | TurnStream: the turn stream any engine can return from Session.turn(). | `TurnStream` | none |
| [`engines/tools.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/tools.py) | Tool calls: ToolCall, what the model asked for; ToolResult, what it gets back; ToolHandler, what runs the call; and call_tool(), which every engine uses to run one safely. | `ToolCall`, `ToolResult`, `ToolHandler`, `call_tool` | json_data |
| [`engines/turn_check.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/turn_check.py) | check_turn(): whether one turn's events follow the rules every engine keeps. | `Finding`, `check_turn` | none |
| [`engines/usage.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/usage.py) | Usage: the tokens and cost of a turn, or of a whole session, in plain numbers. | `Usage` | none |
| [`engines/values.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/values.py) | The checks the engine types share: names, text and JSON values, each with a clear message. | `check_type`, `check_text`, `check_name`, `check_optional_name`, `frozen_json`, `frozen_object` | json_data |

## engines/contract

The contract suite: the shared tests that prove an engine implements horkos.engines correctly.

**Depends on:** json_data.

**Used by:** none.

**Tests:** none

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`engines/contract/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/contract/__init__.py) | The contract suite: the shared tests that prove an engine implements horkos.engines correctly. | `DEFAULT_TIMEOUT`, `HANDLER_ERROR_TEXT`, `TOOL_RESULT_TEXT`, `EngineContract`, `EngineHarness`, `Scenario`, `ScenarioSetup` | none |
| [`engines/contract/failures.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/contract/failures.py) | Rules for failures and early ends: failed turns, interrupt, closing a stream, cancelling. | `FailureRules` | none |
| [`engines/contract/handler.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/contract/handler.py) | RecordingHandler: the tool handler the suite gives every turn. | `HandlerError`, `RecordingHandler` | none |
| [`engines/contract/harness.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/contract/harness.py) | EngineHarness, what an engine's tests implement to run the contract suite, and Scenario, the situations the suite asks a harness to provoke. | `Scenario`, `ScenarioSetup`, `EngineHarness` | none |
| [`engines/contract/lifecycle.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/contract/lifecycle.py) | Rules for a session's life: start, one turn at a time, sessions side by side, and stop. | `LifecycleRules` | none |
| [`engines/contract/running.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/contract/running.py) | How every rule runs: in its own event loop, under the harness's timeout, with each session it starts stopped afterwards, even when the rule fails. | `run_rule`, `prepare`, `open_session`, `Turn`, `collect`, `run_turn`, `handler_for`, `scenario_turn` and 4 more | none |
| [`engines/contract/schema_check.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/contract/schema_check.py) | schema_problems(): whether tool arguments fit a tool's JSON Schema, for the tool-call rule. | `schema_problems` | json_data |
| [`engines/contract/settings_rules.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/contract/settings_rules.py) | Rules for what a session runs at: the applied model and effort, effort levels, and resume. | `SettingsRules` | none |
| [`engines/contract/tool_rules.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/contract/tool_rules.py) | Rules for tool calls: they pair up, reach the handler, return its result, and survive errors. | `ToolRules` | none |
| [`engines/contract/turns.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/contract/turns.py) | Rules for the shape of every turn: event types, the one final event, and messages. | `TurnRules` | none |
| [`engines/contract/usage_rules.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/contract/usage_rules.py) | Rules for usage: every ended turn reports it, and a session's usage is their sum. | `UsageRules` | none |

## engines/fake

The fake engine: an engine that runs no model, and follows a script instead, deterministically.

**Depends on:** config, json_data, output.

**Used by:** cli, config.

**Tests:** [`server/tests/engines/fake/`](https://github.com/horkoshq/horkos/tree/main/server/tests/engines/fake/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`engines/fake/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/fake/__init__.py) | The fake engine: an engine that runs no model, and follows a script instead, deterministically. | `DEFAULT_REPLY`, `FAKE_EFFORTS`, `FAKE_PRICES`, `PACE`, `PLACEHOLDERS`, `RETRYABLE_BY_KIND`, `Action`, `CallTool` and 23 more | none |
| [`engines/fake/actions.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/fake/actions.py) | The actions a fake engine's script runs, in order, in a turn: each a frozen dataclass that says what to do, and whose events() yields what it does. | `chunks`, `stream`, `Say`, `CallTool`, `Wait`, `Notify`, `Fail`, `Silent` and 1 more | json_data |
| [`engines/fake/commands.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/fake/commands.py) | horkos fake run: run one session of a fake engine script, and print what each turn does. | `script_tools`, `answer_every_tool`, `event_data`, `show`, `run`, `run_command` | config, output |
| [`engines/fake/engine.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/fake/engine.py) | FakeEngine: the engine that runs no model and follows a FakeScript, deterministically. | `FakeEngine` | none |
| [`engines/fake/parse.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/fake/parse.py) | parse_script(): a FakeScript from plain data, as YAML or JSON load it. | `render`, `ScriptProblem`, `ScriptError`, `parse_script` | json_data |
| [`engines/fake/placeholders.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/fake/placeholders.py) | Placeholders: the {names} that a Say's text and a CallTool's string arguments may hold, filled in when the action runs. | `PlaceholderValues`, `check_placeholders`, `fill`, `check_json_placeholders`, `fill_json` | json_data |
| [`engines/fake/script.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/fake/script.py) | FakeScript: what a fake engine does in each turn, as an ordered list of Rules and a default. | `Match`, `Rule`, `FakeScript` | none |
| [`engines/fake/session.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/fake/session.py) | FakeSession: one agent's session on a FakeEngine, playing the engine's script turn by turn. | `FakeSession` | none |
| [`engines/fake/transcript.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/fake/transcript.py) | The transcript: a record of everything a fake engine's sessions received or did, in order. | `SessionStarted`, `InputReceived`, `ToolReturned`, `TurnInterrupted`, `SessionStopped`, `Transcript` | none |
| [`engines/fake/turn.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/fake/turn.py) | FakeTurn: what an action sees and does while one turn of a fake session runs. | `sleep`, `FakeTurn` | none |
| [`engines/fake/usage.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/engines/fake/usage.py) | The fake engine's usage: token counts worked out from the text, and invented prices. | `FakePrice`, `price_for`, `tokens`, `turn_usage` | none |
