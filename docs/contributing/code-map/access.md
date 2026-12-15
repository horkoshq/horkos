---
title: "Code map: access"
description: "horkos.access: every call to the room server proves it comes from the operator. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# access

Every call to the room server proves it comes from the operator.

**Depends on:** client, config, logs, output, server, state.

**Used by:** backups, cli, client, rooms, secrets, server.

**Tests:** [`server/tests/access/`](https://github.com/horkoshq/horkos/tree/main/server/tests/access/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`access/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/access/__init__.py) | horkos.access: every call to the room server proves it comes from the operator. | `ACCESS_TOKEN`, `CODE_PREFIX`, `CODE_SECONDS`, `PATTERNS`, `SESSION_PREFIX`, `TOKEN_PREFIX`, `AccessError`, `CantWriteToken` and 17 more | none |
| [`access/checks.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/access/checks.py) | What a request carries: a credential from the Authorization header only, never from the URL. | `bearer`, `in_url` | none |
| [`access/commands.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/access/commands.py) | horkos open, and horkos token check, rotate and path: the commands that use the access token. | `stop`, `room`, `client`, `open_command`, `register` | client, config, output, state |
| [`access/errors.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/access/errors.py) | The access errors: each says what happened and the fix, and carries its catalogue code. | `AccessError`, `CantWriteToken`, `TokenFileError`, `TokenMissing`, `TokenUnreadable`, `TokenUnsafe`, `TokenMalformed` | none |
| [`access/formats.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/access/formats.py) | The three credentials' formats: a prefix that says what each is, then random URL-safe text. | `new_access_token`, `new_sign_in_code`, `new_session_token`, `digest`, `carries_credential` | none |
| [`access/links.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/access/links.py) | The sign-in link horkos open makes, and how it opens it. | `bad_url`, `sign_in_base`, `open_browser` | client, server |
| [`access/refusals.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/access/refusals.py) | Refusals: what each one says, and how they're logged without a flood filling the logs. | `Refusal`, `refusal`, `RefusalLog` | logs |
| [`access/sessions.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/access/sessions.py) | Sessions: the room's credentials as the running server keeps them, by digest, in memory only. | `Sessions` | logs |
| [`access/token_commands.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/access/token_commands.py) | horkos token check, rotate and path. | `row`, `check_command`, `rotate_command`, `path_command` | client, output, state |
| [`access/token_file.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/access/token_file.py) | The token file, `&lt;state folder>/access-token`: the access token and a newline, nothing else. | `token_path`, `unsafe_mode`, `unsafe_folder`, `write_token`, `read_token`, `remove_token` | state |
| [`access/verdicts.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/access/verdicts.py) | Verdicts: what a credential turned out to be, and how a session is named in the logs. | `Verdict`, `session_label`, `find` | none |
