---
title: "Code map: repos"
description: "horkos.repos: the repositories the room works in, read from horkos.yaml's repos. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# repos

The repositories the room works in, read from horkos.yaml's repos.

**Depends on:** config, git_tool, json_data, output, secrets.

**Used by:** cli, server.

**Tests:** [`server/tests/repos/`](https://github.com/horkoshq/horkos/tree/main/server/tests/repos/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`repos/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/repos/__init__.py) | horkos.repos: the repositories the room works in, read from horkos.yaml's repos. | `AmbiguousRepo`, `ConflictingRepo`, `DubiousOwnership`, `Finding`, `GitNotAllowed`, `GitReadError`, `RemoteAddress`, `Repo` and 15 more | none |
| [`repos/allowlist.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/repos/allowlist.py) | The read-only runner's rules: the commands it may run, the options every command gets, and the environment git runs with. | `allowed`, `without_repository_variables`, `git_environment` | secrets |
| [`repos/changes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/repos/changes.py) | horkos repos add and remove: change the repos in horkos.yaml through the config writer. | `add_command`, `remove_command` | config, output |
| [`repos/checks.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/repos/checks.py) | Each check inspect runs on one repo, in order, read-only and offline. | `CHECKS`, `BranchSource`, `Collected`, `Finding`, `Status` | none |
| [`repos/cli.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/repos/cli.py) | Adds horkos repos, its check, add and remove to the root app and the home screen. | `register` | output |
| [`repos/commands.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/repos/commands.py) | horkos repos: the list of repos with each one's status, and horkos repos check. | `repos_command`, `read`, `list_command`, `finding_items`, `check_command` | config, output |
| [`repos/errors.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/repos/errors.py) | The errors horkos.repos raises, each with what happened, the fix and its catalogue code. | `RepoError`, `UnknownRepo`, `AmbiguousRepo`, `ConflictingRepo`, `GitReadError`, `DubiousOwnership`, `GitNotAllowed` | none |
| [`repos/evidence.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/repos/evidence.py) | The evidence of a piece of work's repo, each kind on its own: a prompt's Repo: line, a path in a clone or a worktree, and a commit. | `named_in`, `owning`, `locate` | none |
| [`repos/findings.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/repos/findings.py) | Finding, one check's result, and Collected, what the checks on one repo find as they go. | `Finding`, `Collected` | none |
| [`repos/git.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/repos/git.py) | The read-only git runner: the only way horkos.repos runs git, on your own repositories. | `GitResult`, `run_git`, `BadCommit`, `check_sha` | git_tool, secrets |
| [`repos/inspect.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/repos/inspect.py) | inspect: what one repo entry points at, checked read-only and offline, as RepoFacts. | `RepoFacts`, `inspect`, `inspect_all` | json_data |
| [`repos/location.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/repos/location.py) | Where a folder's repository is: its git dir and common dir, and whether it's bare. | `Location`, `read_location`, `common_dir`, `refresh`, `same_folder` | none |
| [`repos/naming.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/repos/naming.py) | What horkos repos add writes for a clone: an id from its folder's name, and its path. | `suggest_id`, `written_path` | none |
| [`repos/registry.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/repos/registry.py) | Repo and RepoRegistry: the repos in horkos.yaml, read once, in the order written. | `shown_path`, `Repo`, `RepoRegistry` | config, json_data |
| [`repos/remote_checks.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/repos/remote_checks.py) | The checks on a repo's remote and push branch, read from the clone, never from the network: the remote exists, github matches its URL, the push branch is known, and it's fetched. | `check_remote`, `check_github`, `check_push_branch`, `check_fetched` | none |
| [`repos/resolve.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/repos/resolve.py) | resolve: which repo a piece of work is in, and how Horkos found it. | `Resolution`, `resolve` | none |
| [`repos/urls.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/repos/urls.py) | Remote URLs: the host and owner/name they point to, and the same URL without credentials. | `RemoteAddress`, `parse_remote_url`, `strip_credentials`, `scrub` | none |
