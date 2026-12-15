---
title: "Code map: secrets"
description: "horkos.secrets: the one way Horkos stores and reads API keys and tokens. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# secrets

The one way Horkos stores and reads API keys and tokens.

**Depends on:** access, config, logs, output, state.

**Used by:** backups, checks, cli, config, git_tool, logs, repos, sample.

**Tests:** [`server/tests/secrets/`](https://github.com/horkoshq/horkos/tree/main/server/tests/secrets/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`secrets/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/secrets/__init__.py) | horkos.secrets: the one way Horkos stores and reads API keys and tokens. | `KNOWN_SECRETS`, `BadSecretValue`, `KeychainFailed`, `KnownSecret`, `MissingSecret`, `NoSecureKeychain`, `Scope`, `SecretFileRefused` and 11 more | none |
| [`secrets/backends.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/secrets/backends.py) | The keychain backends Horkos allows on each system, and the ones it refuses by name. | `Refusal`, `configured` | none |
| [`secrets/command_kit.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/secrets/command_kit.py) | What every horkos secret command shares: its options, the name and scope it's given, the keychain it uses, and how it ends on an error, with no value in any of them. | `fail`, `say`, `parse_name`, `scope_for`, `keychain_for` | output |
| [`secrets/commands.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/secrets/commands.py) | horkos secret: set, list, unset and check. | `set_command`, `unset_command`, `check_command` | logs, output, state |
| [`secrets/config_guard.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/secrets/config_guard.py) | The horkos.yaml secret guard: no secret is ever written in the config, or set through it. | `Finding`, `looks_like_token`, `secret_key`, `scan` | access |
| [`secrets/environment.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/secrets/environment.py) | child_environment: the environment every process Horkos starts gets, with no secret in it. | `is_secret_variable`, `child_environment` | none |
| [`secrets/errors.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/secrets/errors.py) | The ways getting or storing a secret can fail, each with what happened and how to fix it. | `SecretsError`, `MissingSecret`, `NoSecureKeychain`, `KeychainFailed`, `SecretFileRefused`, `BadSecretValue`, `no_keychain_fixes` | none |
| [`secrets/keychain.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/secrets/keychain.py) | The OS keychain: reads and writes through the one allowed backend this system has. | `Keychain`, `pick` | none |
| [`secrets/listing.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/secrets/listing.py) | horkos secret list: every secret, set or missing, where it comes from, and what needs it. | `project_for`, `project_config`, `refusal_lines`, `list_command`, `status_row` | config, output, state |
| [`secrets/names.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/secrets/names.py) | Secret names, the registry of every secret Horkos asks for, and the variables that hold them. | `BadSecretName`, `SecretName`, `name_from_variable`, `FormatHint`, `KnownSecret`, `known` | none |
| [`secrets/prompt.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/secrets/prompt.py) | How `horkos secret set` takes a value: a hidden prompt, or one line of standard input. | `Refused`, `read_value` | output |
| [`secrets/secret_file.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/secrets/secret_file.py) | HORKOS_SECRET_&lt;NAME>_FILE: a secret in a file, as Docker, Compose and Kubernetes mount them. | `read_file` | none |
| [`secrets/sources.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/secrets/sources.py) | Where a secret comes from, in order. | `Where`, `account`, `from_environment`, `from_keychain`, `find`, `get_secret`, `require_secret`, `where_is` | none |
| [`secrets/store.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/secrets/store.py) | Writing secrets: set_secret and unset_secret, which touch only the keychain. | `Saved`, `value_problem`, `set_secret`, `unset_secret`, `custom_names`, `check` | none |
| [`secrets/value.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/secrets/value.py) | SecretValue: a secret's text, wrapped so that it never prints by accident. | `SecretValue`, `revealed_values` | none |
