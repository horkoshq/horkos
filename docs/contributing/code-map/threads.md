---
title: "Code map: threads"
description: "horkos.threads: threads and messages, and the one writer of their events. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# threads

Threads and messages, and the one writer of their events.

**Depends on:** config, files, json_data, ledger, logs, output, rooms, state, text_rules.

**Used by:** cli, files, server.

**Tests:** [`server/tests/threads/`](https://github.com/horkoshq/horkos/tree/main/server/tests/threads/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`threads/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/__init__.py) | horkos.threads: threads and messages, and the one writer of their events. | `EMPTY`, `Complete`, `Decision`, `OpenThread`, `Outcome`, `Post`, `Refused`, `RenameThread` and 17 more | none |
| [`threads/text.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/text.py) | The text rules of threads and messages: titles, reasons, ids, tags, and message text. | `clean_title`, `clean_reason`, `check_id`, `check_tag`, `base_id`, `made_id`, `clean_message` | text_rules |
| [`threads/model.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/model.py) | ThreadStatus, Thread and ThreadBook: what a thread is, and every thread at once. | `ThreadStatus`, `Thread`, `main_of`, `Opened`, `ThreadBook` | rooms |
| [`threads/actions.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/actions.py) | The actions on threads and messages, each a frozen request, and the settings decide reads. | `Settings`, `Action`, `OpenThread`, `OnThread`, `RenameThread`, `TagThread`, `Change`, `Complete` and 2 more | config |
| [`threads/events.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/events.py) | The thread and message events in the ledger, their streams, payloads and keys, and ReplayError. | `thread_stream`, `messages_stream`, `open_key`, `post_key`, `opened`, `renamed`, `tagged`, `changed` and 2 more | json_data, rooms |
| [`threads/errors.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/errors.py) | ThreadError: a refused thread action or post, with what happened, the fix, its code and status. | `ThreadError`, `not_found`, `changed`, `room_ended`, `main_fixed`, `id_taken`, `key_reused`, `too_many_open` and 8 more | rooms |
| [`threads/attachments.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/attachments.py) | Attachments: a message carries files its room already holds, named by id, never their bytes. | `too_many_files`, `unknown_file`, `duplicate_file`, `file_elsewhere`, `check_list`, `check_files` | files, rooms |
| [`threads/decide.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/decide.py) | decide(rooms, threads, action, settings, now, previous, files=...): what an action does, without doing it. | `Decision`, `Refused`, `Unchanged`, `Write`, `decide` | files, ledger, rooms |
| [`threads/decision.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/decision.py) | What decide returns, and the checks its orders share: the text rules, finding the room and the thread, and the open-thread and tag rules. | `Write`, `Unchanged`, `Refused`, `clean`, `clean_tags`, `main_title`, `find_room`, `find_thread` and 2 more | ledger, rooms, text_rules |
| [`threads/lifecycle.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/lifecycle.py) | The changes to a thread that exists: rename, tag, complete and reopen, by the order of checks for an action on a thread (horkos.threads.decide). | `on_thread` | ledger, rooms |
| [`threads/evolve.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/evolve.py) | evolve(book, event, rooms): the threads after one more event. | `evolve` | json_data, ledger, rooms |
| [`threads/service.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/service.py) | ThreadService: the one writer of thread and message events, and the only part of horkos.threads with I/O. | `ThreadChange`, `Outcome`, `ThreadService` | files, ledger, logs, rooms |
| [`threads/replay.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/replay.py) | load_threads(reader, rooms): every thread, rebuilt from the ledger's thread events alone. | `load_threads` | ledger, rooms |
| [`threads/start.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/start.py) | start_threads: the thread service as the server starts it. | `start_threads` | files, ledger, logs, rooms |
| [`threads/messages.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/messages.py) | Messages, read from the ledger: a thread's page, one message by id, and a thread's newest. | `MessagePage`, `message_page`, `newest_message`, `message_seq`, `one_message` | ledger |
| [`threads/history.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/history.py) | A thread's lifecycle history: its events, newest first, a page at a time, from its own stream. | `entry`, `thread_history` | json_data, ledger, rooms |
| [`threads/describe.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/describe.py) | How a thread and a message are shown: as JSON, in the list's order, and with a tone. | `tone`, `message_id`, `attached`, `message_json`, `thread_json`, `activity`, `ordered`, `etag` | files, json_data, ledger, output, rooms |
| [`threads/where.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/where.py) | Which room and thread a command names, and the books the read commands rebuild. | `Books`, `settings_of`, `read_books`, `split`, `which_room`, `active_ids`, `read_room`, `read_thread` | config, files, ledger, output, rooms, state |
| [`threads/commands.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/commands.py) | horkos threads: a room's threads, read from the ledger. | `threads_command`, `newest`, `thread_item`, `list_threads` | ledger, output, rooms |
| [`threads/show.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/show.py) | horkos threads show: one thread's facts, and its lifecycle history newest first, read from the ledger as horkos threads reads it (horkos.threads.commands). | `history_item`, `show_command` | json_data, ledger, output, rooms |
| [`threads/changes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/changes.py) | horkos threads new, rename, tag, complete and reopen: each change goes through the server. | `new_command`, `rename_command`, `tag_command`, `change`, `complete_command`, `reopen_command` | output, rooms, state |
| [`threads/remote.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/remote.py) | What the commands that change threads or post share: the room a change is for, the API paths, and the one result line, through the rooms' Session (horkos.rooms.session). | `room_for`, `path`, `done`, `target` | rooms |
| [`threads/talk.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/talk.py) | horkos post and horkos read: say something in a thread, and read back what was said. | `post_command`, `read_command` | ledger, output, rooms |
| [`threads/printing.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/printing.py) | Message text printed in a terminal, so that no text in the ledger can drive it. | `shown`, `print_text`, `print_files` | files, output, text_rules |
| [`threads/cli.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/cli.py) | Adds horkos threads and its commands, horkos post and horkos read, to the root app and the home screen. | `register` | output |
| [`threads/attach.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/threads/attach.py) | horkos post --file: every file checked here first, then each uploaded, then one post. | `checked`, `within_limits`, `upload_all`, `attached_words` | files, output, rooms, state |
