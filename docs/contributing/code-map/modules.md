---
title: "Code map: top-level modules"
description: "The modules at the top of horkos, outside any package: what each is, offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# Top-level modules

Horkos: a control room for coding agents, gated on the operator's GO.

`horkos` in Uses and Used by means its `__init__.py`.

| Module | What it is | Offers | Uses | Used by |
| --- | --- | --- | --- | --- |
| [`__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/__init__.py) | Horkos: a control room for coding agents, gated on the operator's GO. | `__version__` | none | backups, cli, logs, server, state |
| [`__main__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/__main__.py) | Run the Horkos command line with `python -m horkos`. | nothing | cli | none |
| [`backup_names.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/backup_names.py) | Backup names: where a copy of a file goes before a migration changes it. | `backup_path`, `newest_backup` | none | config, ledger |
| [`cli.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/cli.py) | The `horkos` command line. | `version_callback`, `root`, `main` | access, backups, checks, config, engines, files, hooks_cli, horkos, ledger, logs, output, repos, rooms, sample, secrets, server, state, templates, threads | __main__ |
| [`durable.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/durable.py) | Durable, owner-only files: how Horkos writes a file so a crash leaves nothing half-done. | `new_private`, `sync_file`, `sync_folder`, `replace`, `private_folder`, `work_folder`, `remove_tree`, `remove` | none | backups, files |
| [`git_tool.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/git_tool.py) | find_git: the one way Horkos finds the git program, shared by the sample repo and horkos.repos. | `GitToolError`, `parse_version`, `check_version`, `skip_launcher`, `find_git` | secrets | repos, sample |
| [`hooks_cli.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/hooks_cli.py) | The `horkos hooks` commands, which Claude Code runs as hooks for contributors to this repo. | `line_cap_command` | checks, output | cli |
| [`json_data.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/json_data.py) | JsonData, the type of plain JSON values, and json_problem(), which checks a value is one. | `json_problem` | none | engines, files, ledger, repos, rooms, server, state, threads |
| [`text_rules.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/text_rules.py) | The character rules every text people type is held to, shared by rooms, threads and messages. | `TextError`, `nfc`, `is_refused`, `refused_character`, `code_point`, `kind_of`, `clean_line` | none | config, files, rooms, threads |
