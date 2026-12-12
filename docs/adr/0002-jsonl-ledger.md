---
title: "ADR-0002: An append-only JSONL ledger for room state"
description: "Room state is an append-only ledger of JSON Lines events, each with a schema version, replayed on start."
status: Superseded by ADR-0005
date: 2026-12-12
---

# ADR-0002: An append-only JSONL ledger for room state

**Status:** Superseded by [ADR-0005](0005-sqlite-event-store.md). **Date:** 12 Dec 2026.

!!! note "Not built yet"
    This ADR records a decision about code that does not exist yet. The ledger is built in P0.8-1 and P0.8-2. Until then, nothing here works.

## Context and problem

A room's state is every ask, queue move, verdict, GO, hold and config change, and who made it. Horkos runs on one machine, and that state stays in a folder on that machine, as `PRIVACY.md` says.

The state must be auditable: anyone must be able to see what happened, in what order, and by whom, after the fact. It must survive a crash or a restart without losing what was recorded. And it must be easy to inspect and back up with ordinary tools, by people who never read the server's code. The question is how to store it.

## Decision drivers

- Auditable: the record of what happened is kept, never rewritten.
- Durable: a crash loses at most the event being written, never earlier ones.
- Inspectable and easy to back up with ordinary tools, on one machine.
- Nothing extra to install or run.
- The format can change over time without breaking old ledgers.

## Options considered

### Append-only JSON Lines, a schema version per event, replayed on start

- Good: plain text files that people can read, `grep` and `diff`, and back up by copying.
- Good: nothing to install or run; Python's standard library reads and writes it.
- Good: appending one line per event never rewrites earlier events, so the file is the audit log.
- Bad: state is rebuilt by replaying every event on start, so start time grows with history.
- Bad: queries over history need code.

### SQLite

- Good: transactions, indexes and queries over history, in one file, with no server, from Python's standard library.
- Bad: rows are updated in place unless the schema forbids it, so the audit trail depends on discipline, not on the format.
- Bad: a binary file: people need a SQLite client to read it, and a diff of two copies says nothing.

### A database server, such as PostgreSQL

- Good: concurrency, queries and mature backup tools.
- Bad: a server to install, run, upgrade and secure on every operator's machine, for one room's data.

### An event store product

- Good: built for append-only streams, with projections and subscriptions.
- Bad: another server to run, and its own storage format to learn, for one writer on one machine.

## Decision

Chosen: an append-only JSONL ledger, because it gives an audit trail by construction, survives restarts and needs nothing to run.

- Each event is one JSON object on one line, with an event type, a time, an actor and a schema version.
- Events are only appended. Nothing in a ledger is edited or deleted; a correction is a new event.
- Each append is one write of a whole line, flushed to disk before the event counts as recorded. A last line cut short by a crash is detected on replay.
- On start, the server replays the ledger in order to rebuild the room's state in memory.
- Each ledger has one writer: one server process holds it at a time.

## Consequences

- Good: the ledger is plain files. People can read, `grep`, `diff` and back them up without Horkos.
- Good: no database to install, run or upgrade.
- Good: appends are atomic per line, and earlier events are never rewritten, so a crash cannot damage history.
- Good: migrations go by event version. A reader upgrades old events as it replays them; it never rewrites the file.
- Bad: replay time grows with history. Snapshots may come later, recorded in a new ADR.
- Bad: one writer per ledger. Two servers cannot share a room's ledger.
- Bad: queries over history, such as every GO given last month, need code that reads the ledger.
- Watch: start time on long-lived rooms, and requests for history queries. Either may call for snapshots or an index, through a new ADR.

## Links

- [Privacy](../community/privacy.md): where the ledger is stored, and what it holds.
- [Roadmap](../community/roadmap.md): the ledger is part of P0.
- [JSON Lines](https://jsonlines.org/), checked 12 Dec 2026.
