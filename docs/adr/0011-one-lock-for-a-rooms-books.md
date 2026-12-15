---
title: "ADR-0011: One lock for the books of a room"
description: "Every book that belongs to a room, starting with threads and messages, decides under the room service's one re-entrant lock, so a decision that reads a room's status can't be overtaken by a change to that room."
status: Accepted
date: 2026-12-14
---

# ADR-0011: One lock for the books of a room

**Status:** Accepted. **Date:** 14 Dec 2026.

## Context and problem

[ADR-0010](0010-books-on-the-ledger.md) gives each book one service with one lock, and names what to watch for: a book that needs another book's state to decide. Threads and messages (P1.3-2) are the first. Their rule that matters most reads the room: an ended room takes no new thread and no new message.

If the thread service had a lock of its own, this could happen:

1. a post decides while its room is active;
2. the room ends, and `room.ended` commits;
3. the post commits after `room.ended`.

The ledger would then hold a message in a room that had ended before it, and every reader of the record would see a rule broken. Each service is correct on its own; only their order goes wrong.

The question is how a book that belongs to a room decides against the room's state without that race.

## Decision drivers

- The rule holds under races, not only one request at a time.
- Each book still has one writer, and `decide` stays pure.
- No deadlock, whatever calls whatever.
- Simple enough that the next book of a room copies it without thinking.
- The cost fits one operator's room, not a multi-tenant service.

## Options considered

### A lock per book, and accept the race

- Good: writes to threads never wait for writes to rooms.
- Bad: the race above is real, and the record can show a message after its room ended. Horkos would record something its own rules forbid.

### A lock per book, and a check at replay

- Good: the same concurrency as a lock per book.
- Bad: the check finds the broken record after it's written, when nothing can undo it: the ledger is append-only. Refusing to start on it punishes the operator for a race in the code.

### One lock for a room's books

- Good: the room's status and the write agree by construction: nothing can change the room between the decision and the commit.
- Good: one lock means one order, so two locks can never be taken in opposite orders.
- Bad: writes to different books, and different rooms, wait on each other.

## Decision

Chosen: one lock, the room service's, for every book that belongs to a room.

1. `RoomService`'s lock is a re-entrant lock (`threading.RLock`), held through `RoomService.serialized()`, a context manager. The room service takes it for its own changes, as before.
2. `ThreadService` has no lock of its own. For every action it enters `rooms.serialized()`, reads `rooms.book` inside it, decides, writes in one transaction, evolves its own book and tells its listeners, all before leaving it.
3. Nothing takes another lock before this one, so there's one order and no deadlock.
4. Re-entrant, so a room listener that calls the thread service, as a later unit may, runs while the room service still holds the lock.

Reads still take no lock: each book is immutable, and a reader takes the current reference.

## Consequences

- Good: an ended room never takes a post, and a completed thread never does either. A concurrency test proves it: 20 threads posting to one room while another thread ends it leave no `message.posted` after `room.ended`.
- Good: the next books of a room copy this: asks (P1.6) and the queue (P1.7) decide under `rooms.serialized()` too.
- Bad: every write in every room waits for the one before it. Each is one SQLite transaction on the operator's machine, a few milliseconds, so it's negligible at one operator's scale. A room with many writers would need a lock per room behind the same `serialized()`.
- Watch: a listener must stay quick, since it runs under the lock every book of a room shares.

## Links

- [ADR-0010: Books on the ledger](0010-books-on-the-ledger.md)
- [Threads and messages](../reference/threads.md), and `server/src/horkos/threads/`
- [Rooms](../reference/rooms.md)
