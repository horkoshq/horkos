---
title: "Code map: rooms"
description: "horkos.rooms: rooms, and the one writer of their events. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# rooms

Rooms, and the one writer of their events.

**Depends on:** access, client, config, json_data, ledger, logs, output, state, text_rules.

**Used by:** backups, cli, config, files, server, threads.

**Tests:** [`server/tests/rooms/`](https://github.com/horkoshq/horkos/tree/main/server/tests/rooms/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`rooms/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/__init__.py) | horkos.rooms: rooms, and the one writer of their events. | `EMPTY`, `Create`, `Decision`, `End`, `Outcome`, `Pause`, `Refused`, `Rename` and 17 more | none |
| [`rooms/text.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/text.py) | The text rules for a room's title and a change's reason, and the default title. | `BIDI_CONTROLS`, `KEPT_CONTROLS`, `TextError`, `code_point`, `refused_character` | text_rules |
| [`rooms/model.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/model.py) | Status, Stamp, Room and RoomBook: what a room is, and every room at once. | `Status`, `Stamp`, `Room`, `Opened`, `RoomBook` | none |
| [`rooms/actions.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/actions.py) | The actions on rooms: Create, Rename, Pause, Resume and End, each a frozen request. | `Action`, `Create`, `OnRoom`, `Rename`, `Change`, `Pause`, `Resume`, `End` | none |
| [`rooms/events.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/events.py) | The room events in the ledger, their streams and payloads, and ReplayError. | `stream_for`, `create_key`, `created`, `renamed`, `changed`, `ReplayError` | json_data |
| [`rooms/errors.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/errors.py) | RoomError: a refused room action, with what happened, the fix, its code and its HTTP status. | `RoomError`, `not_found`, `ended`, `too_many_active`, `changed`, `key_reused`, `bad_text`, `reason_required` | json_data |
| [`rooms/decide.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/decide.py) | decide(book, action, settings, now): what an action does, without doing it. | `Opening`, `Write`, `Unchanged`, `Refused`, `decide` | config, ledger |
| [`rooms/evolve.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/evolve.py) | evolve(book, event): the rooms after one more event. | `evolve` | json_data, ledger |
| [`rooms/service.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/service.py) | RoomService: the one writer of room events, and the only part of horkos.rooms with I/O. | `RoomChange`, `Outcome`, `RoomService` | config, ledger, logs |
| [`rooms/replay.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/replay.py) | load_book(reader): every room, rebuilt from the ledger's room events alone. | `load_book` | ledger |
| [`rooms/start.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/start.py) | start_rooms: the room service as the server starts it. | `start_rooms` | config, ledger, logs |
| [`rooms/history.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/history.py) | A room's history: its events, newest first, a page at a time, from its own stream. | `HistoryPage`, `entry`, `room_history` | json_data, ledger |
| [`rooms/describe.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/describe.py) | How a room is shown: as JSON, in the list's order, and with its tone in the terminal. | `stamp_json`, `room_json`, `ordered`, `etag` | json_data, ledger, output |
| [`rooms/commands.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/commands.py) | horkos rooms and horkos rooms show: the rooms, read from the ledger. | `when`, `by_words`, `stamp_words`, `read_book`, `rooms_command`, `room_item`, `list_rooms` | ledger, output |
| [`rooms/changes.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/changes.py) | horkos rooms new, rename, pause, resume and end: each change goes through the running server. | `new_command`, `rename_command`, `change`, `pause_command`, `resume_command`, `end_command` | config, output, state |
| [`rooms/cli.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/cli.py) | Adds horkos rooms and its commands to the root app and the home screen. | `register` | output |
| [`rooms/session.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/session.py) | Session: the running server a horkos rooms change talks to, through horkos.client. | `path`, `Session` | access, client, output, state |
| [`rooms/show.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/rooms/show.py) | horkos rooms show: one room's facts, and its history newest first, read from the ledger as horkos rooms reads it (horkos.rooms.commands). | `history_item`, `show_command` | json_data, ledger, output |
