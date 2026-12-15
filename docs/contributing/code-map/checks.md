---
title: "Code map: checks"
description: "horkos.checks: Repository checks: the 500-line rule, the generated files exempt from it, and the dependency licence and vulnerability checks. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# checks

Repository checks: the 500-line rule, the generated files exempt from it, and the dependency licence and vulnerability checks.

**Depends on:** output, secrets.

**Used by:** cli, hooks_cli.

**Tests:** [`server/tests/checks/`](https://github.com/horkoshq/horkos/tree/main/server/tests/checks/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`checks/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/__init__.py) | Repository checks: the 500-line rule, the generated files exempt from it, and the dependency licence and vulnerability checks. | nothing | none |
| [`checks/annotations.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/annotations.py) | Write check results as GitHub Actions workflow commands, so they show inline on a pull request. | `OutputFormat`, `escape_data`, `escape_property`, `error_command`, `violation_annotation` | none |
| [`checks/audit.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/audit.py) | Sort the advisories that pip-audit and `pnpm audit` report into those to fix and the rest. | `AuditReportError`, `Advisory`, `AuditReport`, `read_report`, `add_pip_audit`, `add_pnpm_audit`, `describe` | none |
| [`checks/cli.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/cli.py) | The `horkos check` commands. | `lines_command`, `generated_command` | output |
| [`checks/commit_rules.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/commit_rules.py) | The commit rules in `.horkos/commits.toml`: the types, scopes, limits and exemptions. | `CommitRules`, `parse_rules`, `load_rules` | none |
| [`checks/commit_title.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/commit_title.py) | Check a commit header or pull request title against the commit rules in `.horkos/commits.toml`. | `TitleKind`, `Problem`, `Verdict`, `check_title`, `first_line`, `message_subject` | output |
| [`checks/commit_title_cli.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/commit_title_cli.py) | The `horkos check commit-title` command: check a commit or PR title against the commit rules. | `shell_quoted`, `commit_title_command` | output |
| [`checks/files.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/files.py) | Find the repository root and the files to check, by asking git. | `CheckError`, `ConfigError`, `UsageError`, `without_bom`, `read_file`, `run_git`, `is_ignored`, `repo_root` and 5 more | output, secrets |
| [`checks/generated.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/generated.py) | Parse `.horkos/generated.txt` and check that every file listed there really is generated. | `GeneratedListError`, `Command`, `Entry`, `parse_command`, `parse_entries`, `load_entries`, `is_exempt`, `EntryResult` and 2 more | none |
| [`checks/globs.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/globs.py) | The one glob matcher used for `.horkos/generated.txt`. | `compile_glob`, `glob_matches` | none |
| [`checks/hashes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/hashes.py) | Check files against a SHA-256 manifest in the format `sha256sum` writes and `sha256sum -c` reads. | `ManifestError`, `Entry`, `ProblemKind`, `Problem`, `parse_manifest`, `load_manifest`, `file_digest`, `check_entries` and 1 more | none |
| [`checks/hashes_cli.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/hashes_cli.py) | The `horkos check hashes` command: prove that exported files were not edited by hand. | `hashes_command` | output |
| [`checks/license_policy.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/license_policy.py) | Read the dependency licence policy, `.horkos/licenses.toml`. | `PolicyError`, `PackageException`, `Source`, `Policy`, `parse_policy`, `load_policy` | none |
| [`checks/license_sources.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/license_sources.py) | Read the dependency inventories that the licence check judges. | `InventoryError`, `Package`, `python_packages`, `pnpm_packages`, `cargo_packages`, `run_inventory`, `collect` | none |
| [`checks/licenses.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/licenses.py) | Judge every dependency's licence against the policy in `.horkos/licenses.toml`. | `Finding`, `LicenseReport`, `problem`, `judge`, `describe`, `summary` | none |
| [`checks/line_cap_hook.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/line_cap_hook.py) | A Claude Code PreToolUse hook that refuses a Write or Edit leaving a file over the limit. | `Decision`, `SkipError`, `Call`, `parse_payload`, `apply_edit`, `verdict`, `decide`, `run` | output |
| [`checks/lines.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/lines.py) | Count lines and find the hand-written files over the 500-line limit. | `Violation`, `is_binary`, `count_lines`, `find_violations` | none |
| [`checks/process_tree.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/process_tree.py) | Run one command, without a shell, and stop it and everything it started if it runs too long. | `Finished`, `GroupOptions`, `new_group_options`, `resolve_program`, `stop_tree`, `run_with_timeout` | secrets |
| [`checks/security_cli.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/security_cli.py) | The `horkos check licenses` and `horkos check audit` commands. | `refuse_json_with_github`, `licenses_command`, `audit_command` | output |
| [`checks/spdx.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/spdx.py) | Parse and evaluate SPDX licence expressions, such as `(MIT OR Apache-2.0) AND Unicode-3.0`. | `SpdxError`, `License`, `And`, `Or`, `parse`, `is_identifier`, `resolve`, `is_allowed` and 1 more | none |
| [`checks/terms.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/terms.py) | The private term list: where it is, what it holds, and how its entries match text. | `TermsConfig`, `load_config`, `ListSource`, `expand_home`, `find_list`, `Term`, `parse_list`, `load_list` and 4 more | none |
| [`checks/terms_cli.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/terms_cli.py) | The `horkos check terms` command: find private terms before they leave this machine. | `terms_command` | output |
| [`checks/terms_sources.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/checks/terms_sources.py) | The texts `horkos check terms` scans, gathered from the working tree or from git's history. | `Text`, `decode`, `current_branch`, `working_tree`, `names`, `stdin_text`, `range_revisions`, `blobs` and 5 more | output, secrets |
