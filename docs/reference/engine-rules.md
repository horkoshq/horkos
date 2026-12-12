<!-- Written by scripts/engine_rules.py from the rule docstrings in server/src/horkos/engines/contract/. Don't edit it: run the script again. -->

The suite has 31 rules, in 6 groups.

### Lifecycle rules

Rules for a session's life: start, one turn at a time, sessions side by side, and stop.

- `test_start_gives_session_id`: start() returns a session whose id is a non-empty string, known before any turn.
- `test_start_failure_raises_start_failed`: When the engine can't start a session, start() raises StartFailed holding an EngineError, never another exception.
- `test_stop_twice_is_harmless`: stop() can be called twice: the second call returns and raises nothing.
- `test_turn_after_stop_raises_closed`: After stop(), turn() raises SessionClosed at once, before any event.
- `test_second_turn_raises_busy`: While a turn runs, turn() on the same session raises SessionBusy at once.
- `test_sessions_run_independently`: Two sessions of one engine run turns at the same time: one's running turn never blocks the other's.
- `test_stop_ends_running_turn`: stop() during a turn ends it: its stream ends with TurnEnded, stop_reason interrupted, as its last event.
- `test_stop_frees_everything`: After stop() returns, no task the session started is still running.

### Settings rules

Rules for what a session runs at: the applied model and effort, effort levels, and resume.

- `test_applied_settings_match_spec`: A session's applied model and effort are the spec's, unless its first turn has a Notice that explains the difference.
- `test_lowered_effort_is_shown`: When the engine lowers the effort, applied shows the level it really runs at, and the first turn has a Notice saying so.
- `test_effort_refused_without_levels`: An engine with no effort levels refuses, with SpecRefused, a spec that sets one.
- `test_resume_refused_without_support`: An engine that can't resume refuses, with SpecRefused, a spec with a resume id.
- `test_resume_continues_session`: A session started with resume_from set to an earlier session's id continues it: its turn ends with TurnEnded, and its reply shows what the earlier session was told.

### Turn rules

Rules for the shape of every turn: event types, the one final event, and messages.

- `test_events_are_engine_events`: Every event a turn yields is one of the EngineEvent types. Runs on each of: text_reply, tool_call, tool_raises, unknown_tool.
- `test_one_final_event_last`: A turn's last event is TurnEnded or TurnFailed, and there is exactly one. Runs on each of: text_reply, tool_call, tool_raises, unknown_tool.
- `test_deltas_join_to_message`: A message's text deltas, joined, equal its MessageDone text, and every delta is followed by the MessageDone of its message. Runs on each of: text_reply, tool_call, tool_raises, unknown_tool.
- `test_reply_ends_completed`: A turn that replies and ends on its own ends with TurnEnded, stop_reason completed, and its reply in a MessageDone.

### Tool rules

Rules for tool calls: they pair up, reach the handler, return its result, and survive errors.

- `test_tool_calls_pair_up`: Each ToolCallFinished follows the ToolCallStarted with its id, and every started call finishes before the turn ends. Runs on each of: tool_call, tool_raises, unknown_tool.
- `test_tool_call_reaches_handler`: When the model calls a tool, the handler gets that very call, with a name the spec declares and arguments valid against the tool's input schema.
- `test_tool_result_goes_back`: The handler's result goes back unchanged: ToolCallFinished carries exactly it, and the reply shows it when the harness says the model repeats it.
- `test_raising_handler_gives_error_result`: A handler that raises gives the model an error result holding the exception's message, and the turn goes on to end with TurnEnded.
- `test_unknown_tool_gives_error_result`: A call to a tool the spec doesn't declare gets an error result without reaching the handler, and the turn goes on to end with TurnEnded.

### Failure rules

Rules for failures and early ends: failed turns, interrupt, closing a stream, cancelling.

- `test_retryable_failure_is_an_event`: A failure that retrying could fix ends the turn with TurnFailed, retryable set, as its one final event: never an exception, never silence.
- `test_fatal_failure_is_an_event`: A failure that retrying can't fix ends the turn with TurnFailed, retryable not set, as its one final event: never an exception, never silence.
- `test_interrupt_ends_turn`: interrupt() during a turn ends it within the timeout, with TurnEnded and stop_reason interrupted as its last event, and the session's next turn works.
- `test_interrupt_without_turn_is_harmless`: interrupt() with no turn running returns and changes nothing: the next turn isn't cut short by it.
- `test_closing_stream_early_frees_session`: Closing a turn's stream with aclose() after its first event ends the turn: no task it started keeps running, and the next turn works, or raises SessionClosed.
- `test_closing_unstarted_stream_frees_session`: Closing a turn's stream before reading any event ends the turn too: the next turn works, or raises SessionClosed, and never SessionBusy.
- `test_cancelling_reader_propagates`: Cancelling the task that reads a turn raises CancelledError in it, never a TurnFailed in its place, and the session's next turn works.

### Usage rules

Rules for usage: every ended turn reports it, and a session's usage is their sum.

- `test_usage_on_every_turn_ended`: Every TurnEnded reports the turn's usage as a Usage, with no negative number. Runs on each of: text_reply, tool_call, tool_raises, unknown_tool.
- `test_session_usage_is_the_sum`: A session's usage starts at zero, and after each turn is the sum of the usage its TurnEnded events reported.
