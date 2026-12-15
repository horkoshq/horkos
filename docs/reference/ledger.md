---
title: Ledger
description: "The ledger: the append-only record of everything that happens in a room, where it lives, how to read it, and its schema."
---

# Ledger

The ledger records everything that happens in a room: every ask, queue move, verdict, GO, hold and config change, in order, with who did it and when. The room's state is rebuilt from it, and anyone can audit it afterwards.

Events are only ever appended. A mistake is corrected by a new event, never by changing an old one, so the ledger shows what happened, not only how things ended up. [ADR-0005](../adr/0005-sqlite-event-store.md) records why it is an SQLite file.

Today, nothing in Horkos writes events yet: rooms are the first writers. The commands below read any ledger, such as one a test or a script made.

## Where it lives

The ledger is the file `ledger.db` in the project's state folder: the one `paths.state` in `horkos.yaml` names, or else the project's own folder under the standard root for your system, such as `~/.local/state/horkos/projects/acme-4efcd6` on Linux. `--ledger PATH` names another file for any `horkos ledger` command. It stays on your machine, as [Privacy](../community/privacy.md) says. `horkos state path` prints the folder, and the [state folder](state-folder.md) page explains where it is on each system and lists every file beside it.

`horkos ledger path` prints the file Horkos reads, to open it in another tool.

## Read it

Every `horkos ledger` command but `migrate` only reads. It opens the file read-only and takes no lock, so it works while the room server writes, and can't change anything. Each takes `--json`.

| Command | What it does |
| --- | --- |
| `horkos ledger list` | The newest events first, 50 at a time. Filter with `--stream`, `--type` (a type, or a prefix ending in a dot, such as `review.`), `--actor`, `--since` and `--until`. `--before` takes the cursor for the next page. `--follow` shows new events as they come, until Ctrl-C. |
| `horkos ledger show <seq>` | One event in full, with its payload. `--current` shows it upcast, as [Upgrades](#upgrades) says. |
| `horkos ledger stats` | How many events, from when to when, the file's size, and the top types. |
| `horkos ledger export` | Every event as JSON Lines, to standard output or `--output FILE`, with the list's filters. `--current` upcasts each. |
| `horkos ledger path` | The ledger file's path. |
| `horkos ledger check` | Every check of the file, as [Checking the ledger](#checking-the-ledger) says. |
| `horkos ledger migrate` | Update an older ledger, after a backup, as [Upgrades](#upgrades) says. The one command here that writes. |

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

## Upgrades

A newer Horkos may change two things in the ledger: the file's schema, such as a new table or index, and what an event's payload holds, such as `ask.created` version 1 becoming version 2. Neither ever changes a recorded event.

**The schema** is migrated with `horkos ledger migrate`, and, once the room server writes the ledger, whenever it starts. Either way, Horkos first backs the ledger up beside it as `ledger.db.v<N>.bak`, where `N` is the version it was, checks the backup, then runs each step in a transaction of its own. A step that fails is rolled back, so the ledger stays at the last version that worked, and the backup is there. A second backup of the same version is `ledger.db.v1-2.bak`, then `-3`: no backup is ever overwritten.

`horkos ledger migrate` shows each step, asks, backs up and migrates. It holds the [state folder's lock](state-folder.md#one-server-per-folder) from start to end, `--check` included, so while the room server runs it's refused with exit code 4 and says which process holds the folder: stop the server, then run it again. While it runs, the server can't start either.

| Flag | What it does |
| --- | --- |
| `--ledger PATH` | The ledger to migrate, instead of `ledger.db` in the state folder. |
| `--check` | Only say whether it needs migrating: exit 1 if it does, 0 if not. Writes nothing. |
| `--yes` | Migrate without asking. Needed without a terminal. |
| `--json` | Print `from`, `to`, `steps`, `backup` and `applied` as JSON, and `holder` when the folder is held. Needs `--yes` to migrate. |

The commands that only read never migrate: on an older ledger they stop and say to run `horkos ledger migrate`. A ledger from a newer Horkos is always refused, with exit code 3: update Horkos, or restore the backup that newer Horkos made.

**Payloads** are converted as events are read. An event recorded at an older version of its type is read as the latest version, one step at a time, wherever the room's state is rebuilt. The event stored on disk stays exactly as it was recorded. `list`, `show` and `export` print events as recorded, the audit trail; `show --current` and `export --current` print them as Horkos reads them now, with `recorded_version` beside `version`.

| Type | Version | What changed |
| --- | --- | --- |
| `message.posted` | 1 to 2 | `files`, the seqs of the files a message attaches. A version 1 message attached none, so it's read with `"files": []`. |

So `horkos ledger show 1042` shows a message posted before attachments as it was recorded, version 1 with no `files`, and `horkos ledger show 1042 --current` shows it as version 2 with `"files": []` and `recorded_version` 1.

## Checking the ledger

Every time Horkos opens the ledger to write, it runs SQLite's quick check first, and refuses a damaged file before anything writes to it. On 100,000 events the quick check takes about 50 milliseconds on a laptop.

`horkos ledger check` runs every check, read-only, so it's safe on a damaged file and while the server runs: SQLite's full integrity check, then the schema's version, each table, trigger, index and view as the schema defines it, and the rules events keep. Seqs have no gaps, times never go back, every payload is a JSON object, every key is used once, and every sequence is at 1 or more. Each problem is printed with where it is, and the exit code is 1.

```text
$ horkos ledger check --ledger damaged.db
✗ integrity_check   SQLite's integrity check stopped: database disk image is malformed.
✗ seq 906 to 955    These events can't be read.
error: The ledger failed 2 checks: damaged.db.
fix: stop the room server and restore a backup of it,
fix: or save what's readable with horkos ledger export --output FILE.
```

If the ledger is damaged:

1. Stop the room server.
2. Save what's readable: `horkos ledger export --output saved.jsonl`. On a damaged file it reads one event at a time past the damage, writes every event it can, and names the seqs it couldn't.
3. Restore the newest backup beside it, such as `ledger.db.v1.bak`: rename the damaged `ledger.db`, then copy the backup to `ledger.db`. Events recorded after the backup are in `saved.jsonl`, not in the restored file.

A backup of the whole state folder, `horkos backup`, comes in a later release.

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
