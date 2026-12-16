---
title: "Code map: ledger"
description: "horkos.ledger: The ledger: the append-only record of everything that happens in a room, in SQLite. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# ledger

The ledger: the append-only record of everything that happens in a room, in SQLite.

**Depends on:** backup_names, config, json_data, logs, output, state.

**Used by:** backups, cli, files, rooms, server, state, threads.

**Tests:** [`server/tests/ledger/`](https://github.com/horkoshq/horkos/tree/main/server/tests/ledger/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`ledger/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/__init__.py) | The ledger: the append-only record of everything that happens in a room, in SQLite. | `MAX_PAGE`, `SCHEMA_MIGRATIONS`, `SCHEMA_VERSION`, `UPCASTERS`, `Clock`, `EventFilter`, `Finding`, `JsonData` and 28 more | none |
| [`ledger/backup.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/backup.py) | Backups: a consistent copy of the ledger, made before a migration changes it. | `backup_ledger` | backup_names, state |
| [`ledger/connect.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/connect.py) | Opening a ledger file: the one writer connection, read-only readers, and the version check. | `check_sqlite_version`, `file_uri`, `open_writer`, `open_reader`, `close_writer` | state |
| [`ledger/errors.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/errors.py) | LedgerError: what went wrong with a ledger, and what to do about it. | `LedgerError`, `DamagedError` | none |
| [`ledger/events.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/events.py) | NewEvent, what a writer appends, and StoredEvent, what the ledger gives back. | `check_name`, `encode`, `encode_payload`, `iso_time`, `NewEvent`, `StoredEvent`, `from_row` | json_data |
| [`ledger/export.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/export.py) | Export: events as JSON Lines, one per line, the same bytes every time for the same ledger. | `export_jsonl` | none |
| [`ledger/filters.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/filters.py) | EventFilter, and the SQL that finds the seqs of the events a filter matches. | `EventFilter`, `keys_sql` | none |
| [`ledger/integrity.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/integrity.py) | Integrity: a quick check before anything writes, and a full check on demand. | `Finding`, `damaged`, `read_error`, `quick_check`, `normalized`, `definitions`, `expected_definitions`, `full_check` | backup_names |
| [`ledger/layout.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/layout.py) | The ledger's schema on disk: applying schema.sql to a new file, and reading an existing one's version. | `schema_text`, `user_version`, `ledger_version`, `newer_error`, `older_error`, `check_schema`, `apply_schema` | backup_names |
| [`ledger/query.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/query.py) | LedgerReader: reading a ledger without ever writing to it, while the server writes. | `reading`, `Page`, `LedgerReader` | none |
| [`ledger/replay.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/replay.py) | Replay: every event in seq order, at its type's latest version, to rebuild a state. | `upcast`, `iter_events`, `fold` | none |
| [`ledger/salvage.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/salvage.py) | Salvage: reading a damaged ledger one event at a time, to keep every event that can be read. | `one_by_one`, `seq_ranges`, `describe` | none |
| [`ledger/stats.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/stats.py) | Stats: how many events a ledger holds, when, and of which types, with its size and versions. | `TypeCount`, `Stats`, `read_stats` | none |
| [`ledger/store.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/store.py) | LedgerStore: the ledger's one writer, which appends events and never changes them. | `system_clock`, `LedgerStore` | none |
| [`ledger/transaction.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/transaction.py) | Transaction: the appends and numbers of one write transaction, all kept or none. | `Transaction` | none |
| [`ledger/upcasters.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/upcasters.py) | UPCASTERS: every upcaster Horkos ships, the one list every feature adds its steps to. | nothing | none |
| [`ledger/upcasting.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/upcasting.py) | Upcasting: reading an event recorded at an older version of its type as the latest version. | `Upcaster`, `Upcasters`, `upcast_event` | none |

## ledger/commands

The `horkos ledger` commands: list, show, stats, export, path and check, which only read, and migrate, the one that writes.

**Depends on:** backup_names, config, logs, output, state.

**Used by:** backups, cli, files, rooms, state, threads.

**Tests:** [`server/tests/ledger/commands/`](https://github.com/horkoshq/horkos/tree/main/server/tests/ledger/commands/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`ledger/commands/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/commands/__init__.py) | The `horkos ledger` commands: list, show, stats, export, path and check, which only read, and migrate, the one that writes. | `ledger_app` | output |
| [`ledger/commands/check.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/commands/check.py) | horkos ledger check: every check of the ledger, read-only, and what each found. | `check_command` | backup_names, output |
| [`ledger/commands/current.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/commands/current.py) | --current: show events upcast to their type's latest version, instead of as recorded. | nothing | none |
| [`ledger/commands/export.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/commands/export.py) | horkos ledger export: the events as JSON Lines, to standard output or a file. | `export_command` | output |
| [`ledger/commands/filters.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/commands/filters.py) | The filter options that list and export share, and the times people type and read. | `parse_time`, `local_time`, `build_filter` | output |
| [`ledger/commands/follow.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/commands/follow.py) | horkos ledger list --follow: the latest events, then each new one, until Ctrl-C. | `follow` | output |
| [`ledger/commands/list.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/commands/list.py) | horkos ledger list: the newest events first, a page at a time, or followed as they come. | `next_page_command`, `show_page`, `list_command` | output |
| [`ledger/commands/location.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/commands/location.py) | Which ledger file a command uses: --ledger, or ledger.db in the project's state folder, by the one rule in horkos.state that horkos serve uses too. | `ledger_location`, `ledger_path`, `hold_state`, `open_ledger` | config, output, state |
| [`ledger/commands/migrate.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/commands/migrate.py) | horkos ledger migrate: bring an older ledger up to the schema this Horkos uses. | `migrate_command` | logs, output, state |
| [`ledger/commands/path.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/commands/path.py) | horkos ledger path: the ledger file Horkos reads, to open it in other tools. | `path_command` | output |
| [`ledger/commands/rows.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/commands/rows.py) | One line per event: seq, local time, type, actor, stream, and the payload cut to fit. | `event_data`, `event_items` | output |
| [`ledger/commands/show.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/commands/show.py) | horkos ledger show &lt;seq>: one event in full, with its payload pretty-printed. | `show_command` | output |
| [`ledger/commands/stats.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/commands/stats.py) | horkos ledger stats: how many events, from when to when, the file, and the top types. | `file_size`, `stats_command` | output |

## ledger/migrations

Schema migrations: the numbered SQL files that bring an older ledger up to SCHEMA_VERSION.

**Depends on:** none.

**Used by:** none.

**Tests:** [`server/tests/ledger/migrations/`](https://github.com/horkoshq/horkos/tree/main/server/tests/ledger/migrations/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`ledger/migrations/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/migrations/__init__.py) | Schema migrations: the numbered SQL files that bring an older ledger up to SCHEMA_VERSION. | `SCHEMA_MIGRATIONS`, `MigrationError`, `SchemaMigration`, `load_migrations`, `migrate_schema`, `plan_schema` | none |
| [`ledger/migrations/registry.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/migrations/registry.py) | Finding the numbered migration files and checking them, before any of them runs. | `SchemaMigration`, `statements`, `read_migration`, `check_versions`, `load_migrations` | none |
| [`ledger/migrations/runner.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/migrations/runner.py) | Running migrations: each file in a transaction of its own, which also stamps its version. | `MigrationError`, `run_step`, `run_steps` | none |
| [`ledger/migrations/upgrade.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/ledger/migrations/upgrade.py) | Upgrading a ledger: a checked backup first, then each pending migration. | `Migrated`, `upgrade_ledger` | none |
