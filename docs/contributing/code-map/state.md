---
title: "Code map: state"
description: "horkos.state: The state folder: where a room keeps its state, and the lock that gives it one server. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# state

The state folder: where a room keeps its state, and the lock that gives it one server.

**Depends on:** backups, config, horkos, json_data, ledger, logs, output.

**Used by:** access, backups, cli, client, config, files, ledger, logs, rooms, secrets, server, threads.

**Tests:** [`server/tests/state/`](https://github.com/horkoshq/horkos/tree/main/server/tests/state/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`state/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/state/__init__.py) | The state folder: where a room keeps its state, and the lock that gives it one server. | `LEDGER_NAME`, `SERVER`, `BadName`, `Holder`, `PathTooLong`, `StateLocation`, `StateLock`, `StateLocked` and 6 more | none |
| [`state/attach.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/state/attach.py) | horkos state attach &lt;folder>: point a project's old state folder at it, after the project moved. | `attach_command` | config, logs, output |
| [`state/commands.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/state/commands.py) | horkos state: path, list and attach, the commands about the folders where projects keep state. | `path_command`, `chosen_by`, `list_command`, `project_facts`, `project_item` | ledger, output |
| [`state/filesystems.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/state/filesystems.py) | The warning for a state folder on a network file system, where the lock may protect nothing. | `mount_type`, `is_unc`, `file_system_type`, `network_warning` | none |
| [`state/holder.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/state/holder.py) | Holder: who holds a state folder's lock, as server.json in that folder says. | `Holder`, `parse_holder`, `read_holder`, `write_holder`, `write_private`, `replace_atomically`, `remove_holder` | horkos, json_data |
| [`state/locate.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/state/locate.py) | Where a command's state folder is, for the commands that name one: horkos state path and attach, and horkos stop. | `fail`, `load`, `locate` | config, output |
| [`state/location.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/state/location.py) | state_folder_for: which state folder, and so which ledger, a command uses. | `StateLocation`, `state_folder_for`, `project_id` | config |
| [`state/lock.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/state/lock.py) | StateLock: one holder per state folder, through a lock the operating system keeps. | `try_lock`, `unlock`, `open_lock_file`, `StateLock`, `recover`, `running_server` | backups |
| [`state/logged.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/state/logged.py) | logged: log a command that changes state to its project's log files, when it has a project. | `existing_state`, `logged` | config, logs, output |
| [`state/paths.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/state/paths.py) | Paths that work on every system: the names Horkos makes in a state folder, and Windows' limit on a path's length. | `BadName`, `PathTooLong`, `name_problem`, `state_path`, `same_folder`, `long_paths_enabled`, `long_path_problem`, `path_too_long` | none |
| [`state/projects.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/state/projects.py) | Project folders under the standard state root: one per project, found by its config folder. | `Project`, `slug`, `read_project`, `write_project`, `all_projects`, `find_project`, `project_folder`, `attach` | json_data |
| [`state/refusal.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/state/refusal.py) | StateLocked, raised when another process holds a state folder's lock, and what it says. | `StateLocked`, `refusal`, `ago` | json_data |
| [`state/standard.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/state/standard.py) | The standard state root: the folder, in the place each system expects, that holds the state folder of every project that doesn't set paths.state. | `known_local_app_data`, `standard_root`, `make_private` | none |
