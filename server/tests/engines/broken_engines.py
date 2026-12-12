"""The broken engines: variants of the reference engine, each breaking exactly one contract rule.

test_contract_catches.py runs the suite on each and checks it fails only the rule in `breaks`:
a rule no variant breaks would be a rule that tests nothing. The variants are in
broken_variants.py.
"""

from dataclasses import dataclass

from tests.engines.broken_variants import (
    AcloseLeaksTask,
    DeltasMismatch,
    EndsWithLimit,
    FatalMarkedRetryable,
    FinishBeforeStart,
    ForgetfulResume,
    HandlerErrorFailsTurn,
    IdAfterFirstTurn,
    IdleInterruptSticks,
    InterruptIgnored,
    LockingEngine,
    MangledArguments,
    NoBusyCheck,
    NoEffortCheck,
    NoFinalOnToolResult,
    NoResumeCheck,
    RaisesOnRetryable,
    ResultNotGivenBack,
    RewritesResult,
    SilentEffortCap,
    StartNeverFails,
    StartRaisesOther,
    StopIgnoresTurn,
    StopLeaksTask,
    StopTwiceFails,
    SwallowsCancel,
    TurnAfterStop,
    TwoFinals,
    UnknownToolReachesHandler,
    UnstartedCloseKeepsBusy,
    UsageMissing,
    UsageNotSummed,
    WrongModel,
    YieldsNonEvent,
    engine_with,
)


@dataclass(frozen=True)
class Broken:
    """One broken engine: its class, the rule it breaks, and how."""

    engine: type
    breaks: str
    how: str


BROKEN = {
    "id_after_first_turn": Broken(
        engine_with(IdAfterFirstTurn),
        "test_start_gives_session_id",
        "has no id until its first turn",
    ),
    "start_raises_other": Broken(
        StartRaisesOther,
        "test_start_failure_raises_start_failed",
        "raises PermissionError when it can't start",
    ),
    "start_never_fails": Broken(
        StartNeverFails,
        "test_start_failure_raises_start_failed",
        "starts a session although its sign-in has expired",
    ),
    "stop_twice_fails": Broken(
        engine_with(StopTwiceFails), "test_stop_twice_is_harmless", "raises on a second stop()"
    ),
    "turn_after_stop": Broken(
        engine_with(TurnAfterStop), "test_turn_after_stop_raises_closed", "runs a turn after stop()"
    ),
    "no_busy_check": Broken(
        engine_with(NoBusyCheck), "test_second_turn_raises_busy", "runs two turns at once"
    ),
    "engine_wide_lock": Broken(
        LockingEngine,
        "test_sessions_run_independently",
        "lets one turn run per engine, not per session",
    ),
    "stop_ignores_turn": Broken(
        engine_with(StopIgnoresTurn),
        "test_stop_ends_running_turn",
        "leaves the running turn going on stop()",
    ),
    "stop_leaks_task": Broken(
        engine_with(StopLeaksTask),
        "test_stop_frees_everything",
        "keeps a heartbeat task after stop()",
    ),
    "wrong_model": Broken(
        WrongModel, "test_applied_settings_match_spec", "runs another model without a Notice"
    ),
    "silent_effort_cap": Broken(
        engine_with(SilentEffortCap),
        "test_lowered_effort_is_shown",
        "lowers the effort without a Notice",
    ),
    "no_effort_check": Broken(
        NoEffortCheck,
        "test_effort_refused_without_levels",
        "has no effort levels but accepts an effort",
    ),
    "no_resume_check": Broken(
        NoResumeCheck, "test_resume_refused_without_support", "can't resume but accepts a resume id"
    ),
    "forgetful_resume": Broken(
        engine_with(ForgetfulResume),
        "test_resume_continues_session",
        "resumes with an empty history",
    ),
    "yields_non_event": Broken(
        engine_with(YieldsNonEvent), "test_events_are_engine_events", "yields a str"
    ),
    "no_final_event": Broken(
        engine_with(NoFinalOnToolResult),
        "test_one_final_event_last",
        "ends a tool call turn without a final event",
    ),
    "two_final_events": Broken(
        engine_with(TwoFinals), "test_one_final_event_last", "yields TurnEnded twice"
    ),
    "deltas_mismatch": Broken(
        engine_with(DeltasMismatch),
        "test_deltas_join_to_message",
        "drops a delta, so deltas and MessageDone differ",
    ),
    "ends_with_limit": Broken(
        engine_with(EndsWithLimit),
        "test_reply_ends_completed",
        "ends a finished reply with stop_reason limit",
    ),
    "finish_before_start": Broken(
        engine_with(FinishBeforeStart),
        "test_tool_calls_pair_up",
        "yields ToolCallFinished before ToolCallStarted",
    ),
    "mangled_arguments": Broken(
        engine_with(MangledArguments),
        "test_tool_call_reaches_handler",
        "passes arguments that break the tool's schema",
    ),
    "rewrites_result": Broken(
        engine_with(RewritesResult), "test_tool_result_goes_back", "drops the result's data"
    ),
    "result_not_given_back": Broken(
        engine_with(ResultNotGivenBack),
        "test_tool_result_goes_back",
        "never gives the result to the model",
    ),
    "handler_error_fails_turn": Broken(
        engine_with(HandlerErrorFailsTurn),
        "test_raising_handler_gives_error_result",
        "ends the turn with TurnFailed when the handler raises",
    ),
    "unknown_tool_reaches_handler": Broken(
        engine_with(UnknownToolReachesHandler),
        "test_unknown_tool_gives_error_result",
        "passes a call to an unknown tool to the handler",
    ),
    "raises_on_retryable": Broken(
        engine_with(RaisesOnRetryable),
        "test_retryable_failure_is_an_event",
        "raises ConnectionError instead of TurnFailed",
    ),
    "fatal_marked_retryable": Broken(
        engine_with(FatalMarkedRetryable),
        "test_fatal_failure_is_an_event",
        "marks an expired sign-in retryable",
    ),
    "interrupt_ignored": Broken(
        engine_with(InterruptIgnored), "test_interrupt_ends_turn", "ignores interrupt()"
    ),
    "idle_interrupt_sticks": Broken(
        engine_with(IdleInterruptSticks),
        "test_interrupt_without_turn_is_harmless",
        "keeps an idle interrupt() for the next turn",
    ),
    "aclose_leaks_task": Broken(
        engine_with(AcloseLeaksTask),
        "test_closing_stream_early_frees_session",
        "leaves a task running when the stream is closed",
    ),
    "unstarted_close_keeps_busy": Broken(
        engine_with(UnstartedCloseKeepsBusy),
        "test_closing_unstarted_stream_frees_session",
        "stays busy when a stream is closed before its first event",
    ),
    "swallows_cancel": Broken(
        engine_with(SwallowsCancel),
        "test_cancelling_reader_propagates",
        "turns cancellation into TurnFailed",
    ),
    "usage_missing": Broken(
        engine_with(UsageMissing), "test_usage_on_every_turn_ended", "ends a reply with no usage"
    ),
    "usage_not_summed": Broken(
        engine_with(UsageNotSummed),
        "test_session_usage_is_the_sum",
        "reports only the last turn's usage for the session",
    ),
}
"""Every broken engine, by name."""
