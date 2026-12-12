---
title: Ledger
description: "The ledger: the append-only record of everything that happens in a room, where it lives, how to read it, and its schema."
---

# Ledger

The ledger records everything that happens in a room: every ask, queue move, verdict, GO, hold and config change, in order, with who did it and when. The room's state is rebuilt from it, and anyone can audit it afterwards.

Events are only ever appended. A mistake is corrected by a new event, never by changing an old one, so the ledger shows what happened, not only how things ended up. [ADR-0005](../adr/0005-sqlite-event-store.md) records why it is an SQLite file.

Today, nothing in Horkos writes events yet: rooms are the first writers. The commands below read any ledger, such as one a test or a script made.

## Where it lives

The ledger is the file `ledger.db` in the state folder that `paths.state` in `horkos.yaml` names. It stays on your machine, as [Privacy](../community/privacy.md) says. This version of Horkos has no standard state folder for your system yet: set `paths.state`, or pass `--ledger PATH` to any `horkos ledger` command.

`horkos ledger path` prints the file Horkos reads, to open it in another tool.

## Read it

Every `horkos ledger` command only reads. It opens the file read-only, so it works while the room server writes, and can't change anything. Each takes `--json`.

| Command | What it does |
| --- | --- |
| `horkos ledger list` | The newest events first, 50 at a time. Filter with `--stream`, `--type` (a type, or a prefix ending in a dot, such as `review.`), `--actor`, `--since` and `--until`. `--before` takes the cursor for the next page. `--follow` shows new events as they come, until Ctrl-C. |
| `horkos ledger show <seq>` | One event in full, with its payload. |
| `horkos ledger stats` | How many events, from when to when, the file's size, and the top types. |
| `horkos ledger export` | Every event as JSON Lines, to standard output or `--output FILE`, with the list's filters. |
| `horkos ledger path` | The ledger file's path. |

`--since` and `--until` take a date or a time, such as `2026-12-10` or `2026-12-10T09:30`, in your local time, or with an offset such as `Z`. `list` shows local times; `export` and `--json` show UTC.

```text
$ horkos ledger list --ledger ledger.db --type review. --limit 4
· 264   2026-12-10 10:28:11  review.verdict  planner   unit:U-200  {"sha":"8352bc85e456559cb70af5f2…
· 263   2026-12-10 10:28:11  review.verdict  reviewer  unit:U-200  {"sha":"250e7b34a4aa07b49e6397d4…
· 260   2026-12-10 10:26:57  review.verdict  planner   unit:U-199  {"sha":"7e834904fc173498b87e4e2b…
· 259   2026-12-10 10:26:57  review.verdict  reviewer  unit:U-199  {"sha":"e10c167dc8b6eaffb74b589b…

4 events, newest first. Run horkos ledger list --ledger ledger.db --type review. --limit 4 --before 259 for the next page.

$ horkos ledger list --ledger ledger.db --type review. --limit 4 --before 259
· 256   2026-12-10 10:25:43  review.verdict  planner   unit:U-198  {"sha":"da6e6d8e8778f742f527b5c2…
· 255   2026-12-10 10:25:43  review.verdict  reviewer  unit:U-198  {"sha":"a1320b9d4de2f8ad4cb59aa7…
· 251   2026-12-10 10:23:52  review.verdict  planner   unit:U-197  {"sha":"17420e940144702bc6b789ef…
· 250   2026-12-10 10:23:52  review.verdict  reviewer  unit:U-197  {"sha":"a7f0c99e80b5244a4767e1fa…

4 events, newest first. Run horkos ledger list --ledger ledger.db --type review. --limit 4 --before 250 for the next page.
```

```text
$ horkos ledger show 261 --ledger ledger.db
Seq       261
Time      2026-12-10 10:27:34  (2026-12-10T10:27:34.000000Z)
Stream    room:R-1
Type      ask.created
Version   1
Actor     dana
Key       ask-60

Payload
{
  "number": 60,
  "title": "Acme task 60",
  "unit": "U-200"
}
```

```text
$ horkos ledger stats --ledger ledger.db
Ledger   ledger.db
Events   266
First    2026-12-10 09:00:00
Last     2026-12-10 10:29:25
Size     92.0 KiB
Schema   version 1
SQLite   3.53.1

Top types, of 5
review.verdict   120  last 2026-12-10 10:28:11
ask.created      60   last 2026-12-10 10:27:34
unit.queued      60   last 2026-12-10 10:28:11
go.given         20   last 2026-12-10 10:28:48
config.changed   6    last 2026-12-10 10:29:25
```

## Open it in other tools

Open the ledger read-only in any SQLite tool. While the room server runs, the folder must be one you can write to: SQLite keeps two small files beside the ledger, `ledger.db-wal` and `ledger.db-shm`, that readers share.

The [sqlite3 shell](https://www.sqlite.org/cli.html), with `-readonly`:

```text
$ sqlite3 -readonly "$(horkos ledger path)"
sqlite> .mode column
sqlite> SELECT seq, time, type, actor FROM events_readable ORDER BY seq DESC LIMIT 3;
seq             time                   type        actor
---  ---------------------------  --------------  -------
266  2026-12-10T10:29:25.000000Z  config.changed  dana
265  2026-12-10T10:28:48.000000Z  go.given        dana
264  2026-12-10T10:28:11.000000Z  review.verdict  planner
```

In it, a write fails with `attempt to write a readonly database`.

On Windows PowerShell, pass the path as `(horkos ledger path)` instead of `"$(horkos ledger path)"`.

[DB Browser for SQLite](https://sqlitebrowser.org/) opens it read-only with `-R`, or `--read-only`:

```sh
sqlitebrowser -R "$(horkos ledger path)"
```

[Datasette](https://docs.datasette.io/en/stable/) serves it in your browser, and runs only read-only SQL:

```sh
datasette "$(horkos ledger path)"
```

Datasette's immutable mode, `datasette -i FILE`, turns off locking and change detection: use it only on a copy that nothing writes to.

## Never edit it

Never change or delete events, in any tool. The ledger is the audit trail of the room, and an edited one can't be trusted. Triggers in the file refuse it anyway: an `UPDATE` or `DELETE` of an event fails with `the ledger is append-only`, whatever tool runs it.

## Export it

`horkos ledger export` writes one event per line, in seq order: its seq, time in UTC, stream, type, version, actor, key and payload, with no spaces and the payload's keys sorted. The same ledger gives the same bytes every time, on every system. Use it to `grep` or `diff` the history, read it with tools that don't speak SQLite, or archive it as plain text.

## The readable views

Two views are made for people opening the file:

- `events_readable`: every event, with its time as ISO 8601 in UTC, to the microsecond.
- `event_types`: each type, how many events have it, and when the first and the last were recorded.

A Ledger view in the web app comes in a later release.

## The schema

The whole schema, as Horkos applies it to a new ledger. Each table, trigger, index and view says what it is for.

```sql
--8<-- "server/src/horkos/ledger/schema.sql"
```
