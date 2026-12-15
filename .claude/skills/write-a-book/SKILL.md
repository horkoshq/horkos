---
name: write-a-book
description: Build a kind of state rebuilt from the ledger, such as rooms, threads or files, as a pure decide, a pure evolve and one service. Use when a feature keeps things that change over time, or changes how a book decides, starts or reads another book.
---

# Write a book

A book is a kind of thing Horkos keeps on the ledger. Every book is built the same way, so the
state the server holds and the state rebuilt from the ledger can't drift.

## Read first

- [Writing a book on the ledger](../../../CONTRIBUTING.md#writing-a-book-on-the-ledger),
  [ADR-0010](../../../docs/adr/0010-books-on-the-ledger.md) and, for a book that belongs to a
  room, [ADR-0011](../../../docs/adr/0011-one-lock-for-a-rooms-books.md).
- The package to copy, `server/src/horkos/rooms/`, then `server/src/horkos/files/`, the newest.

## Steps

1. **The package**, under `server/src/horkos/`, with its modules listed in its `__init__.py`
   docstring in the order a change flows, one per line, as `server/src/horkos/rooms/__init__.py`
   does: the code map reads that order.
2. **`model.py`**: the frozen book and its items, with lookup by reference. A book that may grow
   to many thousands copies one bucket per change, as `server/src/horkos/files/model.py` does.
3. **`actions.py`**: one frozen action per change people can ask for.
4. **`events.py`**: its event types, streams, keys and payloads: the change-the-ledger skill.
5. **`errors.py`**: its refusals and its `ReplayError`: the add-an-error-code skill.
6. **`decide.py`**: pure, its order of checks written in its docstring; a retry with a known
   ledger key answers from the book.
7. **`evolve.py`**: pure, the only code that turns its events into state.
8. **`service.py`**: the one writer, deciding and writing in one `store.transaction()`, numbers
   from `next_number`, then evolving, swapping and telling its listeners. A room's book decides
   under `rooms.serialized()`, as `server/src/horkos/files/service.py` does.
9. **`replay.py` and `start.py`**: rebuild from its type prefix at start, and log that it loaded:
   the add-a-log-event skill. A new start event joins the list in
   `server/tests/server/test_commands.py`.
10. **Start it with the others** in `start_books`, in `server/src/horkos/server/books.py`, after
    the books it reads, and give `ServerContext` in `server/src/horkos/server/context.py` its
    service. Build it there, never in `create_app`. The tests' context, built by
    `server/tests/server/kit.py` as `open_context` builds it, gets the service too.
11. **`describe.py`**, the JSON its routes answer with, its settings and its CLI: the
    add-an-api-route, add-a-config-key and add-a-cli-command skills.
12. **Tests** in `server/tests/<package>/`, shaped like `server/tests/rooms/`: the decide table,
    the order of checks pair by pair, evolve's impossible histories, the service, start, a
    concurrency test like `server/tests/rooms/test_concurrency.py`, and the state machine, with
    a kit such as `server/tests/files/records_kit.py`. A book that writes files of its own is
    listed, with what it writes, in `server/tests/config/test_one_way_to_write.py`.
13. **Docs**: a reference page shaped like `docs/reference/rooms.md`, with the order of checks,
    "How it's stored" and "Problems and fixes", and its place in
    `docs/concepts/how-horkos-works.md`: the write-docs skill.

## Done when

- `just check` passes, with 100% coverage on the new package where the spec asks.
- The state machine passes the `local` profile: a rebuild always equals the service's book.
- `just code-map` lists the package in its reading order.

## Mistakes seen before

- Copying the whole book on every change took about 3 minutes to rebuild 100,000 file records;
  #53 split the book into 256 buckets, and it takes 1.4 s.
- When #53 added `start_books`, it moved `ServeError` into
  `server/src/horkos/server/books.py` to avoid an import cycle; `context.py` re-exports it.
