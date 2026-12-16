---
title: "Code map: output"
description: "horkos.output: The CLI output kit: how every `horkos` command prints. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# output

The CLI output kit: how every `horkos` command prints.

**Depends on:** none.

**Used by:** access, backups, checks, cli, config, engines, files, hooks_cli, ledger, logs, repos, rooms, sample, secrets, server, state, templates, threads.

**Tests:** [`server/tests/output/`](https://github.com/horkoshq/horkos/tree/main/server/tests/output/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`output/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/output/__init__.py) | The CLI output kit: how every `horkos` command prints. | `CHECKS`, `EVERY_DAY`, `GET_STARTED`, `HISTORY`, `TRY_AND_TEST`, `AsciiOption`, `ColorMode`, `ColorOption` and 27 more | none |
| [`output/commands.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/output/commands.py) | Typer apps and commands that share the kit's settings and output options. | `HomeCommand`, `home_commands`, `home_groups`, `add_home_command`, `new_app`, `merge_settings`, `store_settings`, `stored_settings` and 2 more | none |
| [`output/confirm.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/output/confirm.py) | Confirmation: a yes or no question, and typed confirmation for the riskiest commands. | `confirm`, `confirm_typed`, `ask_line` | none |
| [`output/console.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/output/console.py) | The writers every `horkos` command prints with. | `Settings`, `Item`, `state_item`, `tone_item`, `Console` | none |
| [`output/context.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/output/context.py) | The home screen's context lines: Project, Room and Needs you. | `ContextValue`, `ContextLine`, `register_context_line`, `context_lines`, `clear_context_lines`, `resolve` | none |
| [`output/exit_codes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/output/exit_codes.py) | The exit codes every `horkos` command uses. | `ExitCode` | none |
| [`output/failures.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/output/failures.py) | Where a command's failure is logged: a hook the logs set while a command is logged. | `failures_logged_by`, `failure_id` | none |
| [`output/home.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/output/home.py) | The home screen a bare `horkos` prints. | `banner_lines`, `render`, `home_document`, `show_home` | none |
| [`output/states.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/output/states.py) | The state vocabulary, read from the packaged copy of design/tokens/states.json. | `State`, `data_text`, `parse_states`, `all_states`, `state` | none |
| [`output/terminal.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/output/terminal.py) | What the terminal can show: colour, Unicode and width, and how to write to it safely. | `ColorMode`, `is_tty`, `is_utf8`, `enable_vt`, `windows_ansi`, `use_color`, `use_ascii`, `terminal_width` and 2 more | none |
| [`output/tones.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/output/tones.py) | The tones of `horkos` output: a symbol, an ASCII fallback and an ANSI 16 colour each. | `AnsiColor`, `ToneName`, `Tone`, `tone`, `sgr`, `paint`, `tone_codes` | none |
| [`output/writes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/output/writes.py) | What every command that writes shares: --yes, the question before writing, and stopping with nothing written, in words and with --json. | `ask`, `stop` | none |
