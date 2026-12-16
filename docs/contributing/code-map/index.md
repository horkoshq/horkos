---
title: "Code map"
description: "Every package and module of Horkos, written from the code: what each is for, what it offers and uses, and the order to read them."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# Code map

The code map is written from the code itself, so it's always right: it lists every package and module with what each one is for, what it offers and what it uses, in the order to read them, so you can find the code a change needs without searching for it.

## How to use it

People and coding agents use it the same way. Read one package page, not the whole map.

1. Read [How the code fits](../how-it-fits.md) once: the layers, and how a request, a ledger
   event and a command move through them.
2. Find the package in the table below.
3. Open its page and read its modules in the order listed.
4. Open the modules you need.

## Server packages

| Package | What it's for | Modules | Depends on | Used by | Tests |
| --- | --- | --- | --- | --- | --- |
| [access](access.md) | Every call to the room server proves it comes from the operator. | checks, commands, errors, formats, links, refusals, sessions, token_commands, token_file, verdicts | client, config, logs, output, server, state | backups, cli, client, rooms, secrets, server | [`server/tests/access/`](https://github.com/horkoshq/horkos/tree/main/server/tests/access/) |
| [backups](backups.md) | Backups and restores of a project's state: horkos backup, and horkos restore. | age, apply, archive, check_commands, cli, commands, confirm, contents, create, disk, encrypt, errors, excluded, extract, file_reader, file_restore, files_match, journal, keys, listing, lock, made, manifest, manifest_read, members, options, prepare, preview, readers, recovery, restore, restore_command, settings, show, snapshot, staging, verify, automatic/ | access, config, durable, files, horkos, ledger, logs, output, rooms, secrets, state | cli, server, state | [`server/tests/backups/`](https://github.com/horkoshq/horkos/tree/main/server/tests/backups/) |
| [checks](checks.md) | Repository checks: the 500-line rule, the generated files exempt from it, and the dependency licence and vulnerability checks. | annotations, audit, cli, commit_rules, commit_title, commit_title_cli, files, generated, globs, hashes, hashes_cli, license_policy, license_sources, licenses, line_cap_hook, lines, process_tree, security_cli, spdx, terms, terms_cli, terms_sources | output, secrets | cli, hooks_cli | [`server/tests/checks/`](https://github.com/horkoshq/horkos/tree/main/server/tests/checks/) |
| [client](client.md) | How a command talks to the room server, with the access token. | http, locate | access, errors, state | access, rooms | [`server/tests/client/`](https://github.com/horkoshq/horkos/tree/main/server/tests/client/) |
| [config](config.md) | horkos.yaml: the models it's checked against, and the loader that reads it. | base, refnames, root, types, commands/, document/, loader/, migrations/, model_choice/, schema/, sections/, writer/ | backup_names, engines, errors, logs, output, rooms, secrets, state, text_rules | access, backups, cli, engines, files, ledger, logs, repos, rooms, secrets, server, state, templates, threads | [`server/tests/config/`](https://github.com/horkoshq/horkos/tree/main/server/tests/config/) |
| [engines](engines.md) | Engines: what runs an agent's session, behind one interface the room uses for all of them. | errors, events, protocol, spec, stream, tools, turn_check, usage, values, contract/, fake/ | config, json_data, output | cli, config | [`server/tests/engines/`](https://github.com/horkoshq/horkos/tree/main/server/tests/engines/) |
| [errors](errors.md) | The error catalogue, one entry per code every user-facing error carries. | access_codes, backup_codes, catalogue, config_codes, config_rules, docs, entry, file_codes, repo_codes, room_codes, thread_codes | logs | client, config, logs | [`server/tests/errors/`](https://github.com/horkoshq/horkos/tree/main/server/tests/errors/) |
| [files](files.md) | Every file kept for a room is recorded in the ledger with who uploaded it, when and under what name, so a file's id always means the same bytes, and each room's quota counts each… | store, upload, formats, names, errors, model, events, decide, evolve, service, start, describe, check, commands, check_command, cli | config, durable, json_data, ledger, logs, output, rooms, state, text_rules, threads | backups, cli, server, threads | [`server/tests/files/`](https://github.com/horkoshq/horkos/tree/main/server/tests/files/) |
| [ledger](ledger.md) | The ledger: the append-only record of everything that happens in a room, in SQLite. | backup, connect, errors, events, export, filters, integrity, layout, query, replay, salvage, stats, store, transaction, upcasters, upcasting, commands/, migrations/ | backup_names, config, json_data, logs, output, state | backups, cli, files, rooms, server, state, threads | [`server/tests/ledger/`](https://github.com/horkoshq/horkos/tree/main/server/tests/ledger/) |
| [logs](logs.md) | Structured logs: every record says what happened, where, why, what it affected, what Horkos did, and what to do next. | backup_events, commands, console, context, emit, errors, events, file_events, files, filters, hooks, pipeline, prune, reader, record, redact, room_events, settings, setup, startup, text, thread_events, timeline, view | config, errors, horkos, output, secrets, state | access, backups, cli, config, errors, files, ledger, rooms, secrets, server, state, threads | [`server/tests/logs/`](https://github.com/horkoshq/horkos/tree/main/server/tests/logs/) |
| [output](output.md) | The CLI output kit: how every `horkos` command prints. | commands, confirm, console, context, exit_codes, failures, home, states, terminal, tones, writes | none | access, backups, checks, cli, config, engines, files, hooks_cli, ledger, logs, repos, rooms, sample, secrets, server, state, templates, threads | [`server/tests/output/`](https://github.com/horkoshq/horkos/tree/main/server/tests/output/) |
| [repos](repos.md) | The repositories the room works in, read from horkos.yaml's repos. | allowlist, changes, checks, cli, commands, errors, evidence, findings, git, inspect, location, naming, registry, remote_checks, resolve, urls | config, git_tool, json_data, output, secrets | cli, server | [`server/tests/repos/`](https://github.com/horkoshq/horkos/tree/main/server/tests/repos/) |
| [rooms](rooms.md) | Rooms, and the one writer of their events. | text, model, actions, events, errors, decide, evolve, service, replay, start, history, describe, commands, changes, cli, session, show | access, client, config, json_data, ledger, logs, output, state, text_rules | backups, cli, config, files, server, threads | [`server/tests/rooms/`](https://github.com/horkoshq/horkos/tree/main/server/tests/rooms/) |
| [sample](sample.md) | The sample repo: Acme Platform, a made-up project whose every commit hash is known in advance. | builder, clock, commands, content, errors, git, history, manifest, people, signing | git_tool, output, secrets | cli | [`server/tests/sample/`](https://github.com/horkoshq/horkos/tree/main/server/tests/sample/) |
| [secrets](secrets.md) | The one way Horkos stores and reads API keys and tokens. | backends, command_kit, commands, config_guard, environment, errors, keychain, listing, names, prompt, secret_file, sources, store, value | access, config, logs, output, state | backups, checks, cli, config, git_tool, logs, repos, sample | [`server/tests/secrets/`](https://github.com/horkoshq/horkos/tree/main/server/tests/secrets/) |
| [server](server.md) | The room server: the HTTP server that the web app, the desktop app and the CLI talk to. | access_token, app, auth_routes, books, commands, context, file_routes, file_upload, lifecycle, listeners, logs, macos_process, message_routes, problems, repo_routes, request_bodies, room_bodies, room_routes, routes, server_process, state_folder, stop_command, stop_event, stopping, thread_bodies, thread_lookup, thread_routes, websocket_auth, windows_stops, middleware/ | access, backups, config, files, horkos, json_data, ledger, logs, output, repos, rooms, state, threads | access, cli | [`server/tests/server/`](https://github.com/horkoshq/horkos/tree/main/server/tests/server/) |
| [state](state.md) | The state folder: where a room keeps its state, and the lock that gives it one server. | attach, commands, filesystems, holder, locate, location, lock, logged, paths, projects, refusal, standard | backups, config, horkos, json_data, ledger, logs, output | access, backups, cli, client, config, files, ledger, logs, rooms, secrets, server, threads | [`server/tests/state/`](https://github.com/horkoshq/horkos/tree/main/server/tests/state/) |
| [templates](templates.md) | Role files: rendering an agent's role with its variables, and checking role files. | commands, files, front_matter, lint, lint_words, markdown_code, render, syntax, variables | config, output | cli | [`server/tests/templates/`](https://github.com/horkoshq/horkos/tree/main/server/tests/templates/) |
| [threads](threads.md) | Threads and messages, and the one writer of their events. | text, model, actions, events, errors, attachments, decide, decision, lifecycle, evolve, service, replay, start, messages, history, describe, where, commands, show, changes, remote, talk, printing, cli, attach | config, files, json_data, ledger, logs, output, rooms, state, text_rules | cli, files, server | [`server/tests/threads/`](https://github.com/horkoshq/horkos/tree/main/server/tests/threads/) |

In Depends on and Used by, a name without a page is a top-level module, and `horkos` is the package's own `__init__.py`.

## Top-level modules

The modules outside any package, `__init__.py`, `__main__.py`, `backup_names.py`, `cli.py`, `durable.py`, `git_tool.py`, `hooks_cli.py`, `json_data.py`, `text_rules.py`, are on [Top-level modules](modules.md).

## Web and desktop

| File | What it is |
| --- | --- |
| [`web/src/App.tsx`](https://github.com/horkoshq/horkos/blob/main/web/src/App.tsx) | The web app's root component: for now, a placeholder page. |
| [`web/src/index.css`](https://github.com/horkoshq/horkos/blob/main/web/src/index.css) | The web app's global styles. |
| [`web/src/main.tsx`](https://github.com/horkoshq/horkos/blob/main/web/src/main.tsx) | The web app's entry point: it renders App into index.html's #root element. |
| [`web/src/test/setup.ts`](https://github.com/horkoshq/horkos/blob/main/web/src/test/setup.ts) | The web tests' setup, run before every test file: see setupFiles in vitest.config.ts. |
| [`desktop/src-tauri/src/lib.rs`](https://github.com/horkoshq/horkos/blob/main/desktop/src-tauri/src/lib.rs) | The Horkos desktop app. |
| [`desktop/src-tauri/src/main.rs`](https://github.com/horkoshq/horkos/blob/main/desktop/src-tauri/src/main.rs) | The desktop app's entry point: it starts the app that lib.rs builds. |

Their tests: [`web/src/App.test.tsx`](https://github.com/horkoshq/horkos/blob/main/web/src/App.test.tsx).

## What the map doesn't tell you

- Why the code is shaped this way: the [architecture decisions](../../adr/index.md).
- What each config key does: the [configuration reference](../../reference/configuration.md).
- What's planned: the [roadmap](../../community/roadmap.md).
- The rules every change follows: [Contributing](../../community/contributing.md).

## Keeping it current

The map is generated: `just code-map` rewrites every page in this folder and removes any it didn't
write. It's listed in `.horkos/generated.txt`, so CI fails when the code's shape changes without it.

It relies on one rule: **every source file says what it is in its first lines.** A Python module
does it in its docstring, whose first sentence is its summary here; a web or desktop file in a
leading comment, whose first line is. The map refuses a file that doesn't, and names it.

A package sets its reading order by listing its modules in its `__init__.py` docstring, one per
line, each line starting with the file name, as `horkos.rooms` does. The rest follow alphabetically.
