---
title: "ADR-0005: An SQLite event store for the ledger"
description: "The ledger is an append-only event table in one SQLite file, through Python's sqlite3, with triggers that refuse every change to an event."
status: Accepted
date: 2026-12-12
---

# ADR-0005: An SQLite event store for the ledger

**Status:** Accepted. **Date:** 12 Dec 2026.

## Context and problem

[ADR-0002](0002-jsonl-ledger.md) chose append-only JSON Lines for the ledger: every ask, queue move, verdict, GO, hold and config change, in order, and who made it. Its drivers still hold: the record is never rewritten, a crash loses nothing recorded, people can inspect and back it up, nothing extra runs, and the format can change without breaking old ledgers.

Building the ledger (P0.8-1) showed what JSONL leaves to our own code: a crash-safe append and a check for a torn last line, an index to page through history without reading all of it, readers that never block the writer, and a backup of a file that is being written. SQLite does each of these, from Python's standard library. The question is whether the ledger should be an SQLite event store instead.

## Decision drivers

- Auditable: an event is only ever appended, never changed, whatever tool opens the file.
- Durable: an event counts as recorded only once it's on disk, and a power cut loses none of those.
- Readable while the server writes, and pageable without reading the whole history.
- Nothing extra to install or run: Python's standard library only.
- Inspectable with ordinary tools, and exportable to plain text.

## Options considered

### Append-only JSON Lines, as ADR-0002 chose

- Good: plain text that people read, `grep` and `diff` without a client.
- Bad: atomic appends, torn-line recovery, indexes and safe live backups are all code we'd write and test ourselves.
- Bad: every page of history reads the file from the start, or keeps an index of our own beside it.

### SQLite as an event store: one append-only table, triggers that refuse changes

- Good: transactions that survive a crash, readers that never block the writer in WAL mode, indexes, and `Connection.backup` for live copies, from the standard library.
- Good: triggers in the file itself refuse every UPDATE and DELETE, so the guarantee holds for every tool that opens it, not only for Horkos.
- Bad: a binary file. People need an SQLite client to read it, and a diff of two copies says nothing. `horkos ledger export` writes JSON Lines for that.

### SQLite as ordinary tables, rows updated in place

- Good: the room's current state is one query away.
- Bad: history is overwritten as it changes, so there is no audit trail, which is the ledger's purpose.

### A database server, such as PostgreSQL

- Good: concurrency, queries and mature tooling.
- Bad: a server to install, run, upgrade and secure on every operator's machine, for one room's data.

## Decision

Chosen: SQLite as an event store, because it keeps ADR-0002's append-only guarantee, enforced in the file, and gives crash-safe transactions, non-blocking readers, indexed pages and live backups with nothing to install.

- One table, `events`, a STRICT table: seq (the rowid), time in microseconds UTC, stream, type, version, actor, a JSON payload checked with `json_valid`, and an optional idempotency key, unique where set.
- Triggers refuse every UPDATE and DELETE of an event, and an insert that would replace one or go back in seq or time. `sequences` is the only table whose rows change, and its numbers only go up.
- Times never go back: when the system clock steps back, new events keep the last recorded time. So seq order is time order, and a time range is a seq range.
- The writer uses WAL mode with `synchronous = FULL`. SQLite's docs say a commit in WAL mode with NORMAL "might roll back following a power loss or system crash"; with FULL, the WAL is synced after every commit.
- One writer: a store object serializes its transactions with a lock. One writer per file across processes is the state folder's lock, in P1.1-2.
- Readers open the file read-only with `query_only` on, so viewing never writes and never waits for the writer.
- An event's key makes appends idempotent: a retry returns the stored event and writes nothing.
- `PRAGMA user_version` holds the schema's version. Migrations and upcasting of old event versions come with P0.8-2.
- The schema is `server/src/horkos/ledger/schema.sql`, published in the [ledger reference](../reference/ledger.md).

## Consequences

- Good: the append-only rule is in the file. A tool that opens the ledger can't change an event.
- Good: pages, filters and stats read indexes, not the whole history, and `EXPLAIN QUERY PLAN` tests prove it on every query.
- Good: readers, such as `horkos ledger list`, work while the server writes.
- Bad: a binary file. `horkos ledger export` writes the same JSON Lines every time for the same ledger, for diffs, grep and archives.
- Bad: `synchronous = FULL` costs one sync per commit. Appending in batches shares it.
- Bad: SQLite 3.38.0 or later is needed: STRICT tables came in 3.37.0, and the JSON functions were built in from 3.38.0. Horkos refuses an older one with a clear error. The Pythons uv installs bundle a newer one.
- Watch: a second process that must write the same ledger, or a ledger too large to page quickly. Either calls for a new ADR.

## Links

- Supersedes [ADR-0002](0002-jsonl-ledger.md).
- [Ledger reference](../reference/ledger.md): the commands, the schema and how to open the file.
- Schema migrations are the numbered SQL files in `server/src/horkos/ledger/migrations/sql/`, run by `migrations/runner.py` after a checked backup, and upcasters of old event versions are in `server/src/horkos/ledger/upcasters.py`. See [Upgrades](../reference/ledger.md#upgrades) and "Changing the ledger" in `CONTRIBUTING.md`.
- [sqlite3 in Python 3.12](https://docs.python.org/3.12/library/sqlite3.html) and [3.13](https://docs.python.org/3.13/library/sqlite3.html): `autocommit`, read-only URIs, `backup`, checked 12 Dec 2026.
- [Write-Ahead Logging](https://www.sqlite.org/wal.html), [PRAGMA statements](https://www.sqlite.org/pragma.html), [STRICT tables](https://www.sqlite.org/stricttables.html) and [JSON functions](https://www.sqlite.org/json1.html), checked 12 Dec 2026.
- [AUTOINCREMENT](https://www.sqlite.org/autoinc.html): without it, a rowid is reused only after a delete, which the triggers refuse. Checked 12 Dec 2026.
