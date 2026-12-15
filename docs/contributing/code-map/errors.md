---
title: "Code map: errors"
description: "horkos.errors: the error catalogue, one entry per code every user-facing error carries. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# errors

The error catalogue, one entry per code every user-facing error carries.

**Depends on:** logs.

**Used by:** client, config, logs.

**Tests:** [`server/tests/errors/`](https://github.com/horkoshq/horkos/tree/main/server/tests/errors/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`errors/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/errors/__init__.py) | horkos.errors: the error catalogue, one entry per code every user-facing error carries. | `CATALOGUE`, `DOCS`, `REPORT`, `UNEXPECTED`, `ErrorCode`, `code_of`, `config_code`, `lookup` | none |
| [`errors/access_codes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/errors/access_codes.py) | The access token's error codes: the server's refusals (auth.\*) and the CLI's (client.\*). | nothing | none |
| [`errors/backup_codes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/errors/backup_codes.py) | The automatic backups' error codes: backup.auto-\*, and backup.cancelled. | nothing | none |
| [`errors/catalogue.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/errors/catalogue.py) | Every error code Horkos shows, except the config's (config_codes.py): data only. | nothing | none |
| [`errors/config_codes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/errors/config_codes.py) | The config's error codes, `config.\*`: data only, one row per ConfigProblem code. | `config_code` | none |
| [`errors/config_rules.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/errors/config_rules.py) | The config's rule codes, `config.\*`: data only, one row per ConfigProblem code of a value's rules, of a role file's content, and of the engine's models (horkos.errors.config_codes joins them with the… | nothing | none |
| [`errors/docs.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/errors/docs.py) | Write the errors page and the log events page from the catalogue and the event registry. | `text`, `sentence`, `bullets`, `section`, `errors_page`, `events_page`, `write`, `main` | logs |
| [`errors/entry.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/errors/entry.py) | ErrorCode: one entry of the error catalogue, the page a code leads to. | `ErrorCode`, `entry` | none |
| [`errors/file_codes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/errors/file_codes.py) | The file store's error codes, files.\*: every refusal FileRefused carries (horkos.files.errors), each with the HTTP status the upload route answers with from P1.3-6c: too-large 413, empty 422,… | nothing | none |
| [`errors/repo_codes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/errors/repo_codes.py) | The repositories' error codes, repos.\*: horkos repos, its checks, and finding a piece of work's repo. | nothing | none |
| [`errors/room_codes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/errors/room_codes.py) | The rooms' error codes, rooms.\*: the API, horkos rooms, and the server's start. | nothing | none |
| [`errors/thread_codes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/errors/thread_codes.py) | The threads' and messages' error codes, threads.\* and messages.\*: the API, horkos threads, horkos post and horkos read, and the server's start. | nothing | none |
