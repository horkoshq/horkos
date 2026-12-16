---
title: "Code map: files"
description: "horkos.files: every file kept for a room is recorded in the ledger with who uploaded it, when and under what name, so a file's id always means the same bytes, and each room's quota counts each… Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# files

Every file kept for a room is recorded in the ledger with who uploaded it, when and under what name, so a file's id always means the same bytes, and each room's quota counts each…

**Depends on:** config, durable, json_data, ledger, logs, output, rooms, state, text_rules, threads.

**Used by:** backups, cli, server, threads.

**Tests:** [`server/tests/files/`](https://github.com/horkoshq/horkos/tree/main/server/tests/files/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`files/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/__init__.py) | horkos.files: every file kept for a room is recorded in the ledger with who uploaded it, when and under what name, so a file's id always means the same bytes, and each room's quota counts each… | `FileBook`, `FileChange`, `FileRecord`, `FileRefused`, `FileService`, `FileStore`, `Format`, `Outcome` and 14 more | none |
| [`files/store.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/store.py) | FileStore: the files folder of one state folder, where each file is kept once by its SHA-256. | `FileStore` | config, durable, logs, state |
| [`files/upload.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/upload.py) | Upload: one file being written into the store, checked as its bytes arrive. | `Stored`, `refused`, `Upload` | config, durable, logs |
| [`files/formats.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/formats.py) | Telling a file's format from its bytes, never from its name or what the sender claims. | `Format`, `TextCheck`, `matches`, `tell` | config, text_rules |
| [`files/names.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/names.py) | The names people give their files, and the rule that an image's or a PDF's name says its format. | `clean_file_name`, `ending`, `check_name` | text_rules |
| [`files/errors.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/errors.py) | FileRefused: why a file wasn't kept, as what happened and the fix, with its code in the error catalogue (horkos.errors.file_codes) and the HTTP status the upload route answers with (P1.3-6c). | `FileRefused`, `kept`, `mib`, `too_large`, `empty`, `format_refused`, `kind_left_out`, `name_mismatch` and 10 more | none |
| [`files/model.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/model.py) | FileRecord and FileBook: what a recorded file is, and every record at once. | `Shelf`, `FileRecord`, `RoomFiles`, `FileBook` | none |
| [`files/events.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/events.py) | The file event in the ledger, its stream, payload and key, and ReplayError. | `stream_for`, `upload_key`, `payload`, `ReplayError` | json_data, rooms |
| [`files/decide.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/decide.py) | decide(rooms, files, action, settings): whether a file kept in the store is recorded for a room, without doing it; and check_fits, the read-only question an upload asks before its first byte. | `Settings`, `Record`, `Write`, `Unchanged`, `Refused`, `check_fits`, `decide` | config, ledger, rooms |
| [`files/evolve.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/evolve.py) | evolve(book, event, rooms): the files after one more event. | `evolve` | json_data, ledger, rooms |
| [`files/service.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/service.py) | FileService: the one writer of file events, and the owner of the file store. | `FileChange`, `Outcome`, `FileService` | ledger, logs, rooms |
| [`files/start.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/start.py) | start_files: the file service as the server starts it, and load_files, the rebuild it uses. | `load_files`, `start_files` | config, ledger, logs, rooms |
| [`files/describe.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/describe.py) | A file as the routes and commands show it: its JSON, its size in words, the record a file reference names, and the headers its download is sent with (horkos.server.file_routes). | `file_json`, `size_words`, `file_seq`, `find_file`, `fallback_name`, `download_headers` | json_data, ledger |
| [`files/check.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/check.py) | The store checked against the ledger, read-only: which recorded files are missing or damaged, and what the store holds that no record names. | `stored_path`, `check_stored`, `Problem`, `StoreCheck`, `check_store` | none |
| [`files/commands.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/commands.py) | Every file job has a command: attach files as you post, see what a room holds, and check that every recorded file is still whole, all printed safely and in JSON too. | `files_command`, `file_item`, `list_files` | ledger, output, rooms, threads |
| [`files/check_command.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/check_command.py) | horkos files check: every recorded file checked against the store, read-only, and what it found. | `check_command` | ledger, output, threads |
| [`files/cli.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/files/cli.py) | Adds horkos files and horkos files check to the root app and the home screen. | `register` | output |
