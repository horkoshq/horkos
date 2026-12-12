"""FakeEngine: the engine that runs no model and follows a FakeScript, deterministically.

The same script and the same inputs always give the same events, the same usage and the same
transcript: there is no randomness, no clock but the scaled waits, no network and no file.
"""

import math
from collections import Counter
from itertools import count
from typing import Final

from horkos.engines.errors import EngineError, SpecRefused, StartFailed
from horkos.engines.events import Notice
from horkos.engines.fake.script import FakeScript
from horkos.engines.fake.session import FakeSession
from horkos.engines.fake.transcript import SessionStarted, Transcript
from horkos.engines.protocol import EngineInfo
from horkos.engines.spec import AppliedSettings, SessionSpec
from horkos.engines.values import check_type

FAKE_EFFORTS: Final = ("low", "medium", "high")
"""The effort levels the fake engine accepts, lowest first, as the capability table gives them."""
INFO: Final = EngineInfo(kind="fake", has_efforts=True, can_resume=True, can_interrupt=True)
"""What the fake engine supports: everything optional, so every contract scenario runs on it."""


class FakeEngine:
    """An engine that plays `script` instead of running a model, for tests, demos and trying
    Horkos with no account and no cost.

    It accepts any model, and an effort of low, medium or high. Each session's inputs are kept
    in `histories`, so a later session can resume one, and everything sessions receive and do is
    kept in `transcript`.
    """

    def __init__(
        self,
        script: FakeScript | None = None,
        *,
        time_scale: float = 1.0,
        effort_cap: str | None = None,
        start_failure: EngineError | None = None,
    ) -> None:
        self.script = FakeScript() if script is None else script
        """What each turn does. FakeScript() answers every turn with the default reply."""
        self.time_scale = time_scale
        """Multiplies every Wait and the pace of streamed text: 0 is instant, which tests use,
        and 1 is natural, for demos."""
        self.effort_cap = effort_cap
        """The highest effort a session runs at, or None. A higher effort is lowered to it,
        with a Notice on the session's first turn: how a demo shows a capped level."""
        self.start_failure = start_failure
        """When set, start() raises StartFailed with this error, as a failed sign-in would."""
        self.histories: dict[str, list[str]] = {}
        """Each session's turn inputs, by session id, resumed turns included."""
        self.transcript = Transcript()
        """Every record of what this engine's sessions received and did."""
        self.rule_fires: Counter[int] = Counter()
        """How many turns each of the script's rules ran, by its index, across all sessions."""
        self._numbers = count(1)
        check_type("script", self.script, FakeScript)
        check_type("time_scale", time_scale, (int, float))
        if not 0 <= time_scale < math.inf:
            raise ValueError(f"time_scale must be 0 or more, got {time_scale}.")
        if effort_cap is not None and effort_cap not in FAKE_EFFORTS:
            raise ValueError(f"effort_cap must be low, medium or high, got {effort_cap!r}.")
        if start_failure is not None:
            check_type("start_failure", start_failure, EngineError)

    @property
    def info(self) -> EngineInfo:
        """kind fake, with efforts, resume and interrupt."""
        return INFO

    async def start(self, spec: SessionSpec) -> FakeSession:
        """Start a session as `spec` says. Raises StartFailed when start_failure is set, and
        SpecRefused for an effort other than low, medium or high, or an unknown resume id."""
        if self.start_failure is not None:
            raise StartFailed(self.start_failure)
        if spec.effort is not None and spec.effort not in FAKE_EFFORTS:
            raise SpecRefused(
                f"The fake engine's efforts are low, medium and high: not {spec.effort}."
            )
        if spec.resume_from is not None and spec.resume_from not in self.histories:
            raise SpecRefused(f"There is no session {spec.resume_from} to resume.")
        session_id = f"fake-{next(self._numbers)}"
        earlier = self.histories.get(spec.resume_from or "", [])
        history = self.histories[session_id] = list(earlier)
        effort, notice = self._capped(spec.effort)
        self.transcript.append(
            SessionStarted(
                session=session_id,
                agent=spec.agent_id,
                model=spec.model,
                effort=effort,
                tools=tuple(tool.name for tool in spec.tools),
                instructions=spec.instructions,
                resumed_from=spec.resume_from,
            )
        )
        applied = AppliedSettings(model=spec.model, effort=effort)
        return FakeSession(
            self, spec, session_id=session_id, applied=applied, history=history, notice=notice
        )

    def _capped(self, effort: str | None) -> tuple[str | None, Notice | None]:
        """The effort a session runs at, and the Notice that says it was lowered, if it was."""
        cap = self.effort_cap
        if effort is None or cap is None or FAKE_EFFORTS.index(effort) <= FAKE_EFFORTS.index(cap):
            return effort, None
        text = (
            f"The effort was lowered from {effort} to {cap}: the fake engine's effort_cap is {cap}."
        )
        return cap, Notice(level="warning", text=text)
