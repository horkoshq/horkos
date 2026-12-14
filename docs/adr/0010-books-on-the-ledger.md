---
title: "ADR-0010: Books on the ledger: pure decide and evolve, one service per book"
description: "Every kind of thing Horkos keeps on the ledger, starting with rooms, is a book: a pure decide that turns an action into events, a pure evolve that turns events into state, and one service that alone writes them, so the live state and a rebuild from the ledger can't drift."
status: Accepted
date: 2026-12-14
---

# ADR-0010: Books on the ledger: pure decide and evolve, one service per book

**Status:** Accepted. **Date:** 14 Dec 2026.

## Context and problem

The ledger ([ADR-0005](0005-sqlite-event-store.md)) records every change in the room as an event, appended and never changed. Rooms (P1.3-1) are the first kind of thing built on it, and asks (P1.6-1), the queue (P1.7-1) and units (P2) follow. Each needs its current state in memory, to answer reads at once and to check the next change against, and each change must land in the ledger.

That's two copies of the same facts: the events, and the state held in memory. If any code changes the state by a path the events don't take, or writes an event the state never sees, they drift, and Horkos would show one thing and record another. Two requests deciding on the same state at once could both pass a check that only one should, such as a limit on active rooms. And a retried request must not act twice.

The question is how each of these books is built, so the state is always what the events say, every change is checked in one order, and the pattern is the same for every book that follows.

## Decision drivers

- State is computed, never stored: rebuilding from the ledger always gives what the server holds.
- One writer per book, so checks and writes happen in order, one at a time.
- Every outcome is plain: changed, unchanged with nothing written, or refused with a fix.
- The rules can be tested without a disk, a clock or a server, exhaustively.
- Reads never wait for a write.
- The next book can copy the pattern without rethinking it.

## Options considered

### State in tables beside the events

- Good: reads are queries, with no replay at start.
- Bad: two sources of truth. Every write must update both in one transaction, and a bug in either drifts silently; the ledger's own tests can't see it.

### Methods on mutable objects, logged as events

- Good: familiar; little code.
- Bad: the rules, the state change and the I/O are mixed in one place, so the rules can't be tested alone, and the code that replays events at start differs from the code that changed the state live. That difference is where drift hides.

### Pure decide and evolve, one service per book

- Good: `evolve` is the only code that turns events into state, used both at start and after every write, so the two can't differ. `decide` holds every rule and reads nothing but its arguments, so it's tested as a table. One service with one lock orders every change.
- Bad: more small types per book: actions, a decision, the book itself. Each change copies the book, which is cheap at hundreds of items but would need care at many thousands.

## Decision

Chosen: pure decide and evolve, with one service per book, because it makes drift impossible by construction rather than by care.

For each book, such as `horkos.rooms`:

1. **`evolve(book, event) -> book`** is pure. Given the state so far and one stored event, upcast, it returns the state after it. It's the only code that turns events into state. It refuses an impossible history, such as a change to an item that doesn't exist, with the event's seq, and the server won't start on one: Horkos never guesses.
2. **`decide(book, action, settings, now) -> Decision`** is pure. It returns the events to write, "unchanged" with the item, or a refusal with what happened, the fix, a code and an HTTP status. It runs a fixed, documented order of checks, so a request with two problems always gets the same answer. Settings and the time are passed in.
3. **One service** holds the current book, a lock, the ledger store, the settings, the clock and its listeners. For each action, inside the lock, it decides, writes the events in one transaction (taking any number from the ledger's sequence in that transaction), evolves the book with the stored events and swaps the reference, then tells its listeners in order. Reads take the current book without the lock: it's immutable.
4. **At start**, the book is rebuilt from that book's events alone, through the type index, upcast and evolved.
5. **Retries** carry a ledger key, and the book remembers the keys it has seen, so a retry is answered from the book and writes nothing.
6. **Listeners** are quick, never block, and a listener that raises is logged and never undoes a change.

## Consequences

- Good: a property test can prove the rule that matters most: after any sequence of actions, the book rebuilt from the ledger equals the service's. Rooms' test runs thousands of random histories.
- Good: the rules are tested as plain tables, cell by cell, with no disk or server.
- Good: the next book (asks, the queue, units) copies `horkos.rooms`, and CONTRIBUTING's "Writing a book on the ledger" says how.
- Bad: one lock per book serialises its writes. Each write is one SQLite transaction on this machine, so this is far from a limit for a room's pace.
- Bad: the whole book is in memory and copied on each change. Fine at hundreds of items; a book that grows to many thousands needs a persistent map instead, behind the same functions.
- Watch: a book that needs to read another book's state to decide, or a write that must span two books in one transaction. Either means a new ADR on how books compose.

## Links

- [ADR-0005: An SQLite event store for the ledger](0005-sqlite-event-store.md)
- [Rooms](../reference/rooms.md), the first book, and `server/src/horkos/rooms/`
- [Ledger](../reference/ledger.md)
