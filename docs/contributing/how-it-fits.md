---
title: How the code fits
description: "How the Horkos code fits together: its layers, how a request, a ledger event and a CLI command move through them, and where to add a config section, a book, a route, a command, a log event or an error code."
---

# How the code fits

The [code map](code-map/index.md) lists every package and module, written from the code. This page
is what no generator can tell you: how the parts work together. Read it once, then use the map.
Paths are under `server/src/horkos/`.

## The layers

Each layer uses only the layers below it. Config and the state folder are at the base, the ledger
stores every event, the books keep what the events add up to, and the server and the CLI are how
people reach them.

```mermaid
flowchart TB
    accTitle: The layers of the Horkos code
    accDescr {
        Four layers, top to bottom. On top, the room server, with its middleware chain and its
        routes, and the CLI, with the output kit and the client. Below them, the books: rooms and
        threads, each a pure decide and evolve and one service, all under one room lock. Below the
        books, the ledger, which appends events to SQLite and never changes them. At the base,
        config, which reads horkos.yaml, and state, the folder and its lock.
    }
    subgraph top [Server and CLI]
        server["server: middleware chain, routes"]
        cli["cli.py and each package's commands: output kit, client"]
    end
    subgraph books [Books, under one room lock]
        rooms["rooms: decide, evolve, RoomService"]
        threads["threads: decide, evolve, ThreadService"]
    end
    ledger["ledger: append-only events in SQLite"]
    base["config: horkos.yaml, and state: the folder and its lock"]
    server --> books
    cli -->|reads| ledger
    cli -->|changes, through the client| server
    books --> ledger
    ledger --> base
    books --> base
```

- **Config and state:** `config/` loads and checks `horkos.yaml`; `state/` finds the state folder
  and holds its lock, so one server runs per folder.
- **The ledger:** `ledger/store.py` is its one writer, `ledger/query.py` reads it without
  writing, and `ledger/upcasting.py` reads an old event at its type's latest version.
- **The books:** rooms and threads are each a pure `decide` and `evolve` plus one service
  ([ADR-0010](../adr/0010-books-on-the-ledger.md)). Threads decide under the rooms' lock,
  `rooms.serialized()`, so a room can't end between a decision and its write
  ([ADR-0011](../adr/0011-one-lock-for-a-rooms-books.md)).
- **The server and the CLI:** `server/app.py` builds the app and its middleware chain, and
  `server/routes.py` adds every route. `cli.py` is the root app; each package registers its own
  commands through the output kit in `output/`, and changes go through `client/`.

## A request

Take `POST /api/rooms/{room}/pause`, step by step:

1. **The listener.** `server/lifecycle.py` starts the server, and `server/listeners.py` listens
   on loopback TCP, a Unix socket or TLS.
2. **The middleware chain,** in the order `server/app.py` runs it, one step per module:
   1. `server/middleware/request_id.py` gives the request an id;
   2. `server/middleware/proxy.py` works out who the client is, behind a trusted proxy;
   3. `server/middleware/host_check.py` checks the Host;
   4. `server/middleware/origin_check.py` checks the Origin of a state change;
   5. `server/middleware/access.py` checks the access token or browser session;
   6. `server/middleware/limits.py` refuses a body over the limit;
   7. `server/middleware/errors.py` runs the route, and turns any error into a problem detail.

   `server/middleware/security_headers.py` adds the security headers to every response.
3. **A route.** `server/room_routes.py` reads the body with `server/room_bodies.py` and makes the
   action, `Pause`, from `rooms/actions.py`.
4. **The service, in a worker thread.** The route calls `RoomService.handle` in
   `rooms/service.py` through `asyncio.to_thread`, since a write waits on the disk. It takes the
   room lock.
5. **Decide.** `rooms/decide.py` checks the action against the book in a fixed order, and
   returns the event to write, "unchanged", or a refusal. It reads no clock or file of its own.
6. **One ledger transaction.** The service appends the event in one `store.transaction()`, in
   `ledger/store.py` and `ledger/transaction.py`: all of it is kept, or none.
7. **Evolve.** `rooms/evolve.py` turns the stored event into the next book, and the service
   swaps it in.
8. **The listeners.** Still inside the lock, the service tells each listener, in order, what
   changed; one that fails is logged and never undoes the change.
9. **The response.** The route answers with JSON from `rooms/describe.py`. A refusal or any
   error becomes a problem detail (`server/problems.py`), with its code from `errors/`.

## A ledger event's life

1. **Appended once,** in one transaction, by the one service that owns its type
   (`ledger/store.py`). It gets the next seq, and it's never written again.
2. **Evolved into a book:** the service runs `evolve` on it straight away (`rooms/evolve.py`,
   `threads/evolve.py`).
3. **Replayed at the next start** from its type prefix: `rooms/replay.py` reads only the events
   whose type starts with `room.`, through the type index, upcasts each and evolves it.
   `server/context.py` does this through `rooms/start.py` and `threads/start.py`.
4. **Read by the CLI** from a read-only rebuild: `rooms/commands.py` opens the ledger with
   `ledger/query.py` and runs the same `load_book`, so it shows exactly what the server holds.
5. **Never changed.** A new payload shape is an upcaster in `ledger/upcasters.py`; a new schema
   is a migration in `ledger/migrations/`. No code updates or deletes a stored event.

## A CLI command

Take `horkos rooms pause`:

1. **The root app,** `app` in `cli.py`, made with `new_app` from `output/commands.py`.
2. **A command registered through the output kit:** `rooms/cli.py` adds the rooms commands with
   `register()`, each with its home group and description.
3. **It reads or changes.** A read, such as `horkos rooms`, opens the ledger read-only
   (`rooms/commands.py`) and works with the server stopped. A change, such as `pause`, goes
   through `horkos.client` to the running server (`rooms/changes.py`, `rooms/session.py`,
   `client/http.py`), with the access token, so the server stays the one writer.
4. **Output through the kit:** a `Console` from `output/console.py` prints for people, or JSON
   with `--json`, and exits with a code from `output/exit_codes.py`.

## Where to add things

- **A config section:** a file in `config/sections/`
  ([Adding a config section](../community/contributing.md#adding-a-config-section),
  [config](code-map/config.md)).
- **A book:** a new package shaped like `rooms/`
  ([Writing a book on the ledger](../community/contributing.md#writing-a-book-on-the-ledger),
  [rooms](code-map/rooms.md)).
- **A route:** a handler beside `server/room_routes.py`, added in `server/routes.py`, inside the
  chain; its body is read in a module like `server/room_bodies.py`
  ([The room server](../community/contributing.md#the-room-server), [server](code-map/server.md)).
- **A command:** registered with the output kit, from the package's `cli.py`
  ([Adding a command](../community/contributing.md#adding-a-command),
  [output](code-map/output.md)).
- **A log event:** registered in `logs/events.py`
  ([Writing logs](../community/contributing.md#writing-logs), [logs](code-map/logs.md)).
- **An error code:** an entry in its area's file, such as `errors/room_codes.py`, which
  `errors/catalogue.py` gathers, added with the error that raises it
  ([Writing logs](../community/contributing.md#writing-logs), [errors](code-map/errors.md)).
