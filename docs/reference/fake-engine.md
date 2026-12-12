---
title: Fake engine
description: "The fake engine runs no model and follows a script: its grammar, placeholders, pacing, usage, transcript, recipes and horkos fake run."
---

# Fake engine

The fake engine is an [engine](engines.md) that runs no model. It follows a script, deterministically, so the same script and the same inputs always give the same events. It's for tests, demos, and trying Horkos with no account and no cost. It passes the whole contract suite, has efforts `low`, `medium` and `high`, resumes sessions, can be interrupted, and takes any model name. Its code is in `horkos.engines.fake`, standard library only, and it never reads a file: the config layer reads the script and passes it in.

## Scripts

A script is an ordered list of rules and a default. For each turn, the first rule whose `when` matches runs its `then` actions, in order. When no rule matches, the `default` actions run; left out, the default replies `(fake) <agent> received: <the first 80 characters of the input>`.

```yaml
rules:
  - when: {agent: reviewer, text_contains: review}
    then:
      - call: lookup
        arguments: {query: "{input}"}
      - say: "Found: {last_result}"
    times: 1
default:
  - say: "Hello."
```

The same script in Python:

```python
from horkos.engines.fake import CallTool, FakeEngine, FakeScript, Match, Rule, Say

script = FakeScript(
    rules=(
        Rule(
            when=Match(agent="reviewer", text_contains="review"),
            then=(CallTool("lookup", {"query": "{input}"}), Say("Found: {last_result}")),
            times=1,
        ),
    ),
    default=(Say("Hello."),),
)
engine = FakeEngine(script, time_scale=0)
```

`parse_script(data)` makes a `FakeScript` from YAML or JSON data, and lists every problem with its key path, such as `rules[2].then[0].say`. `times` is how often a rule fires before it stops matching, counted across every session of the engine, so a retry or a resumed session doesn't start it again. Left out, a rule fires every time.

### Match fields

Every field is optional, and every field set must hold.

| Field | YAML | Python | Matches when |
| --- | --- | --- | --- |
| `agent` | `agent: reviewer` or `agent: [reviewer, builder]` | `Match(agent="reviewer")` or `Match(agent=("reviewer", "builder"))` | the agent's id is that one, or one of those. |
| `text_contains` | `text_contains: review` | `Match(text_contains="review")` | the input contains the text, ignoring case. |
| `text_matches` | `text_matches: "^go\\b"` | `Match(text_matches=r"^go\b")` | the regular expression matches somewhere in the input, as `re.search` does. It's checked when the script is read. |
| `turn` | `turn: 2` | `Match(turn=2)` | it's the session's turn with that number, from 1. A resumed session goes on counting. |

### Actions

| YAML | Python | What it does |
| --- | --- | --- |
| `say: "Looking."`, with `chunk: word`, `line` or `whole` | `Say("Looking.", chunk="word")` | Streams the text as `TextDelta` events, a word at a time by default, then a `MessageDone`. |
| `call: lookup`, with `arguments: {query: "{input}"}` | `CallTool("lookup", {"query": "{input}"})` | Calls the tool through the room's handler: `ToolCallStarted`, then `ToolCallFinished` with the result. |
| `wait: 2` | `Wait(2)` | Pauses for 2 seconds, times the time scale. An interrupt ends the turn at once. |
| `notify: "Slow today."`, with `level: warning` or `info`, the default | `Notify("warning", "Slow today.")` | Sends a `Notice`. |
| `fail: rate_limited`, with `message`, and optionally `retryable` and `retry_after` | `Fail("rate_limited", "Too many requests.", retry_after=2)` | Ends the turn with `TurnFailed`. `retryable` defaults by kind: true for `rate_limited`, `overloaded`, `network` and `timeout`. |
| `silent` | `Silent()` | Ends the turn at once, completed, with no message. |
| `work_until_interrupted`, or `work_until_interrupted: "Thinking"` | `WorkUntilInterrupted("Thinking")` | Streams the text, "Working" by default, then waits until the turn is interrupted or stopped. |

When the actions run out with no final event, the turn ends `completed`.

### Placeholders

The text of `say`, and each text in a `call`'s arguments, can hold placeholders, filled in when the action runs:

- `{agent}`: the agent's id.
- `{input}`: the turn's input.
- `{turn}`: the turn's number, from 1.
- `{last_result}`: the content of the last tool result in this turn, or nothing.

A format spec works too, such as `{input:.80}` for the first 80 characters. Write `{{` and `}}` for a brace. Any other name is an error when the script is read.

## Pacing

Each streamed piece of text waits `PACE`, 0.03 seconds, before it's sent, and `wait` pauses for its seconds. Both are multiplied by the time scale: 1 is natural, for demos; 0 is instant, for tests; 2 is twice as slow. Nothing is random.

## Usage and prices

Each `TurnEnded` carries usage. Tokens are counted as one per 4 characters, rounded up. Input tokens count the instructions and the input; output tokens count all the text the turn said. From a session's second turn, the instructions' tokens count as cached.

The cost comes from `FAKE_PRICES`, in US dollars per million tokens. The prices are invented, so that cost reports have something to show; no provider charges them.

| Model | Input | Cached input | Output |
| --- | --- | --- | --- |
| `fake-fast` | 0.50 | 0.05 | 2 |
| `fake-deep` | 10 | 1 | 40 |
| any other name | 2 | 0.20 | 8 |

## Settings

`FakeEngine(script, *, time_scale=1.0, effort_cap=None, start_failure=None)`. With `effort_cap`, a higher effort is lowered to it, and the first turn has a warning `Notice`, as a capped plan would. With `start_failure`, an `EngineError`, `start()` raises `StartFailed`.

## Transcript

`engine.transcript` records what the engine was told, in order, as frozen records: `SessionStarted`, `InputReceived`, `ToolReturned`, `TurnInterrupted` and `SessionStopped`. Each names its session and agent. `transcript.for_agent("reviewer")` keeps one agent's records, and `transcript.inputs()` lists the inputs, so a test can check what the room sent.

## Recipes

Each recipe is a file in `docs/reference/fake-scripts/`, and a test reads and runs each one.

| Recipe | File |
| --- | --- |
| An agent that never answers | [never-answers.yaml](fake-scripts/never-answers.yaml) |
| A slow agent | [slow-agent.yaml](fake-scripts/slow-agent.yaml) |
| A rate limit, then recovery on the next turn | [rate-limit-then-recover.yaml](fake-scripts/rate-limit-then-recover.yaml) |
| A tool call that quotes its result | [tool-and-quote.yaml](fake-scripts/tool-and-quote.yaml) |
| A scripted two-turn conversation | [two-turn-conversation.yaml](fake-scripts/two-turn-conversation.yaml) |

```yaml title="rate-limit-then-recover.yaml"
--8<-- "docs/reference/fake-scripts/rate-limit-then-recover.yaml"
```

## Try a script

`horkos fake run <script>` runs one session of a script: one turn per `--text`, or one per line of standard input until it ends. Every tool the script calls answers `(fake tool) <name> was called`. `--agent`, `--model`, `--effort` and `--time-scale` set the session; `--json` prints one JSON object per event. A script with a problem prints each one at its line and exits 3.

```console
$ horkos fake run docs/reference/fake-scripts/tool-and-quote.yaml --text "Please look up the merge rules."
· turn          1: Please look up the merge rules.
Let me check.
~ tool          lookup {"query": "Please look up the merge rules."}
✓ result        (fake tool) lookup was called
The lookup says: (fake tool) lookup was called
✓ completed     20 in (0 cached), 15 out, $0.00016 on fake-balanced
```

```console
$ horkos fake run docs/reference/fake-scripts/rate-limit-then-recover.yaml --text "Ship it." --text "Ship it."
· turn          1: Ship it.
✗ failed        rate_limited: Too many requests: wait, then try again. (retryable, retry after 2 s)
· turn          2: Ship it.
Back to work on: Ship it.
✓ completed     14 in (12 cached), 7 out, $0.0000624 on fake-balanced
```

## Use it in horkos.yaml

```yaml
engine:
  kind: fake
  script: fake.yaml
  time_scale: 0.5
  effort_cap: medium
```

`script` is a YAML file in the folder that holds `horkos.yaml`, and `horkos config validate` reads it, so a problem in it shows at its own line, such as `fake.yaml:14:9: rules[2].then[0]: shout isn't an action`. The keys are in the [configuration reference](configuration.md#enginescript). Starting the room's agents on the engine that `engine.kind` names is P1.11-1.
