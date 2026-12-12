"""The fake engine: an engine that runs no model, and follows a script instead, deterministically.

It's for tests, demos, and trying Horkos with no account and no cost. A FakeScript is an ordered
list of Rules, each a Match and the actions it runs, and a default for turns no rule matches:

    from horkos.engines.fake import CallTool, FakeEngine, FakeScript, Match, Rule, Say

    script = FakeScript(rules=(
        Rule(
            when=Match(agent="reviewer", text_contains="review"),
            then=(CallTool("lookup", {"query": "{input}"}), Say("Found: {last_result}")),
        ),
    ))
    engine = FakeEngine(script, time_scale=0)  # 0: no pauses, as tests want.
    session = await engine.start(spec)

parse_script() makes the same script from YAML or JSON data. The package is the standard library
only, like horkos.engines, and reads no file: the config layer reads a script and passes it in.
See docs/reference/fake-engine.md.
"""

from horkos.engines.fake.actions import (
    RETRYABLE_BY_KIND,
    Action,
    CallTool,
    Chunking,
    Fail,
    Notify,
    Say,
    Silent,
    Wait,
    WorkUntilInterrupted,
)
from horkos.engines.fake.engine import FAKE_EFFORTS, FakeEngine
from horkos.engines.fake.parse import ScriptError, ScriptProblem, parse_script
from horkos.engines.fake.placeholders import NAMES as PLACEHOLDERS
from horkos.engines.fake.script import DEFAULT_REPLY, FakeScript, Match, Rule
from horkos.engines.fake.session import FakeSession
from horkos.engines.fake.transcript import (
    InputReceived,
    SessionStarted,
    SessionStopped,
    ToolReturned,
    Transcript,
    TranscriptRecord,
    TurnInterrupted,
)
from horkos.engines.fake.turn import PACE
from horkos.engines.fake.usage import FAKE_PRICES, FakePrice

__all__ = [
    "DEFAULT_REPLY",
    "FAKE_EFFORTS",
    "FAKE_PRICES",
    "PACE",
    "PLACEHOLDERS",
    "RETRYABLE_BY_KIND",
    "Action",
    "CallTool",
    "Chunking",
    "Fail",
    "FakeEngine",
    "FakePrice",
    "FakeScript",
    "FakeSession",
    "InputReceived",
    "Match",
    "Notify",
    "Rule",
    "Say",
    "ScriptError",
    "ScriptProblem",
    "SessionStarted",
    "SessionStopped",
    "Silent",
    "ToolReturned",
    "Transcript",
    "TranscriptRecord",
    "TurnInterrupted",
    "Wait",
    "WorkUntilInterrupted",
    "parse_script",
]
