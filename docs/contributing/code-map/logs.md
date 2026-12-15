---
title: "Code map: logs"
description: "horkos.logs: Structured logs: every record says what happened, where, why, what it affected, what Horkos did, and what to do next. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# logs

Structured logs: every record says what happened, where, why, what it affected, what Horkos did, and what to do next.

**Depends on:** config, errors, horkos, output, secrets, state.

**Used by:** access, backups, cli, config, errors, files, ledger, rooms, secrets, server, state, threads.

**Tests:** [`server/tests/logs/`](https://github.com/horkoshq/horkos/tree/main/server/tests/logs/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`logs/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/__init__.py) | Structured logs: every record says what happened, where, why, what it affected, what Horkos did, and what to do next. | `EVENTS`, `FOLDER`, `KEYS`, `LEVELS`, `LEVEL_MEANINGS`, `VARIABLE`, `BadLogLevel`, `CommandFailed` and 21 more | none |
| [`logs/backup_events.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/backup_events.py) | The automatic backups' events (P1.1-8), and backup.files_skipped, registered by events.py in the backups area: here so the registry stays a module of its own size. | nothing | none |
| [`logs/commands.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/commands.py) | horkos logs: read the project's log files, filter them, follow them, and tell one error's story. | `opt`, `logs_command`, `fail`, `emit`, `list_lines`, `tell_error`, `register` | output, state |
| [`logs/console.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/console.py) | The console: records on stderr, as text for a person at a terminal, as JSON lines otherwise. | `Skip`, `console_handler` | none |
| [`logs/context.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/context.py) | log_context: what was in progress when a record was written, carried without passing it by hand. | `log_context`, `current_context`, `run_in_thread_with_context` | none |
| [`logs/emit.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/emit.py) | event(): write one registered event, at its registered level, under its area's logger. | `checked`, `event_logger`, `record_extra`, `one_line`, `event` | none |
| [`logs/errors.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/errors.py) | log_error: one error, logged once, with everything someone needs to fix it. | `new_error_id`, `type_name`, `message_of`, `fix_of`, `cause_chain`, `error_object`, `log_error` | errors |
| [`logs/events.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/events.py) | The event registry: every event name a log record can carry, with its level and area. | `Event`, `register`, `strict`, `r` | none |
| [`logs/file_events.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/file_events.py) | The files' events, of the store (P1.3-6a) and of records (P1.3-6b), registered by events.py in the files area: here so the registry stays a module of its own size. | nothing | none |
| [`logs/files.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/files.py) | The log files: `&lt;state folder>/logs/horkos-&lt;UTC start>-&lt;pid>.jsonl`, rotated without renames. | `make_folder`, `SegmentFiles` | none |
| [`logs/filters.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/filters.py) | The filters of `horkos logs`: by level, time, event, context and text. | `BadLogsOption`, `parse_when`, `Filters`, `make_filters` | none |
| [`logs/hooks.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/hooks.py) | The last net: exceptions nobody caught become one critical record, written before the exit. | `crashed`, `install_hooks`, `loop_handler` | none |
| [`logs/pipeline.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/pipeline.py) | The pipeline: records leave the logging thread through a bounded queue to one writer thread. | `number`, `Levels`, `Enqueue`, `Writer`, `drain` | none |
| [`logs/prune.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/prune.py) | Deleting old segments: past logging.keep_days, then the oldest while over max_total_mb. | `Caps`, `segments`, `prune` | none |
| [`logs/reader.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/reader.py) | Reading the logs folder: every segment, merged in time order, filtered, and followed. | `Tally`, `parse`, `read_segment`, `when`, `read_all`, `context_of`, `error_of`, `Follower` and 1 more | none |
| [`logs/record.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/record.py) | A log record as Horkos writes it: one event, fully described, as one JSON object per line. | `build`, `structured`, `clean`, `JsonFormatter` | none |
| [`logs/redact.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/redact.py) | The secret filter: the last defence that keeps a secret out of every log line. | `scrub`, `scrub_all`, `known_secrets`, `SecretFilter` | secrets |
| [`logs/room_events.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/room_events.py) | The rooms' events (P1.3-1), registered by events.py in the rooms area: here so the registry stays a module of its own size. | nothing | none |
| [`logs/settings.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/settings.py) | LogSettings: the levels and caps one process logs with, from the flag, the environment and the config, highest first: | `BadLogLevel`, `LogSettings`, `checked_level`, `resolve` | config |
| [`logs/setup.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/setup.py) | start_logging and stop_logging: one pipeline per process, from start-up to the last record. | `Running`, `running`, `start_logging`, `flush_logs`, `stop_logging`, `quiet_until_started` | none |
| [`logs/startup.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/startup.py) | The start-up record: what a bug report needs to know about the process, in its first record. | `startup_fields`, `logged_command`, `CommandFailed`, `log_failure` | config, horkos, output |
| [`logs/text.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/text.py) | The text format: a record for a person reading a terminal, one line plus an error's fix. | `shown`, `render_text`, `json_safe`, `escape`, `TextFormatter` | none |
| [`logs/thread_events.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/thread_events.py) | The threads' and messages' events (P1.3-2), registered by events.py in their areas: here so the registry stays a module of its own size. | nothing | none |
| [`logs/timeline.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/timeline.py) | An error's story for `horkos logs --error &lt;id>`: its record, and what led up to it. | `find_error`, `timeline` | none |
| [`logs/view.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/logs/view.py) | How `horkos logs` prints a record for a person, and one error's story with --error. | `painter`, `show_line`, `show_error`, `hint`, `plural` | output |
