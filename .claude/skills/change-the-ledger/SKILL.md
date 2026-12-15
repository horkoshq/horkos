---
name: change-the-ledger
description: Add a ledger event type, change what a recorded event's payload holds, or add a stream or a way of reading the ledger. Use when a feature records a new kind of event in the ledger, or a field must be added to, renamed in or removed from an event type already recorded.
---

# Change the ledger

The ledger is the room's audit trail: a stored event is never updated or deleted, so every
change to what events hold has a version, and old events are read at the latest one. Each type
is owned by one book, which declares its streams, keys and payloads in its own `events.py`.

## Read first

- [Changing the ledger](../../../CONTRIBUTING.md#changing-the-ledger) and
  [ADR-0005](../../../docs/adr/0005-sqlite-event-store.md).
- [A ledger event's life](../../../docs/contributing/how-it-fits.md#a-ledger-events-life).
- A book's events module to copy: `server/src/horkos/threads/events.py`, whose docstring lists
  each stream, payload and key.
- `server/src/horkos/ledger/upcasters.py` and `server/src/horkos/ledger/upcasting.py`.

## Steps

1. **Name the type** in the book's `events.py`: dotted, starting with the book's prefix, such as
   `thread.` (its `PREFIX`), so replay finds it through the type index. A type read only a page
   at a time, such as `message.posted`, takes a prefix of its own and no replay.
2. **Pick its stream and key.** One stream per thing, such as `messages:R-2/checkout-api`, so a
   page reads the stream index alone (`server/src/horkos/ledger/filters.py`). A retried request
   carries a key, such as `messages.post:` and its Idempotency-Key.
3. **Write its payload** in the module's docstring, exactly as recorded, with its version.
4. **Teach evolve the type,** in the book's `evolve.py`, refusing an impossible history with the
   event's seq. A type read by pages, not replayed, gets a reader instead, such as
   `server/src/horkos/threads/messages.py`.
5. **A payload change** records new events at the next version, keeping a constant per type when
   others stay behind. Add an `Upcaster` to `UPCASTERS` in `server/src/horkos/ledger/upcasters.py`,
   a pure function from the old payload to the new that imports nothing from the book, and
   update that module's docstring.
6. **Test the upcaster** in `server/tests/ledger/test_upcasting.py` on a fixture of the old
   payload, exactly as an earlier unit recorded it.
7. **Read through upcasting.** Replay and pages call `upcast`, or `iter_events` and `fold`. A
   lookup that returns the event as stored, such as `LedgerReader.find_key`, must be upcast
   before a book decides on it. `horkos ledger show <seq> --current` shows an event upcast.
8. **A new way to read** is a `LedgerReader` method in `server/src/horkos/ledger/query.py`, with
   its query plan in `server/tests/ledger/test_plans.py` and a test in
   `server/tests/ledger/test_query.py`, as #49 added `find_key`; say which index it reads in
   that module's or `server/src/horkos/ledger/filters.py`'s docstring, as #49 did.
9. **A schema change** is a migration in `server/src/horkos/ledger/migrations/sql/`, by the
   rules in its `README.md`, with `server/src/horkos/ledger/schema.sql` and `SCHEMA_VERSION` in
   `server/src/horkos/ledger/layout.py` changed to match.
10. **Document it** in the book's reference page, under "How it's stored", such as
    `docs/reference/threads.md`, and in `docs/reference/ledger.md` when reading changes.
11. Before changing the store itself, run the property tests' `local` profile, as Changing the
    ledger says.

## Done when

- `just server-test` passes, with the upcaster tested on its old fixture.
- No code updates or deletes a stored event, and every reader returns the latest version.
- The payloads in `events.py` and the reference page match what's written.
