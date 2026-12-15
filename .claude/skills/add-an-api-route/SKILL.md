---
name: add-an-api-route
description: Add or change an HTTP route of the room server, inside its middleware chain, with its body rules, its refusals and its tests. Use when the web app, the desktop app or the CLI needs something over the API that no route offers, or a route's body, answer or statuses change.
---

# Add an API route

Every request to the room server passes the same chain of checks, then a route. A route reads
its input strictly, hands any change to a book's service in a worker thread, and answers with
JSON or a problem detail, so every route behaves alike and none skips a check.

## Read first

- [The room server](../../../CONTRIBUTING.md#the-room-server) and
  [ADR-0007](../../../docs/adr/0007-room-server-security-model.md); for credentials,
  [ADR-0009](../../../docs/adr/0009-local-access-token.md).
- [A request, in How the code fits](../../../docs/contributing/how-it-fits.md#a-request).
- Routes to copy: `server/src/horkos/server/room_routes.py` for JSON bodies,
  `server/src/horkos/server/file_routes.py` and `server/src/horkos/server/file_upload.py` for a
  stream.

## Steps

1. **A route module** beside `server/src/horkos/server/room_routes.py`, whose docstring lists
   each route, its answer and its statuses, with the sources and dates it relies on.
2. **Wrap each handler with `answered`**, from `server/src/horkos/server/room_routes.py`, so a
   body it can't read is 400 and a book's refusal is its problem detail. A new refusal type is
   the add-an-error-code skill.
3. **Read the body** in a bodies module, as `server/src/horkos/server/room_bodies.py` does, on
   `server/src/horkos/server/request_bodies.py`: known keys only, or 400 `request.bad` naming
   what's wrong, never the value.
4. **Enter `log_context(...)`** with the room, thread or file id before the work: the
   add-a-log-event skill.
5. **Call the service** through `asyncio.to_thread`, and any disk read or write too: both wait
   on the disk. Reading a book needs no thread.
6. **Retries and versions** where they apply: `idempotency_key` and `if_match` from
   `server/src/horkos/server/room_bodies.py`, an `ETag` on each response with one item, and
   201 with `Location` for a new one, 200 for a retry.
7. **Answer** with the item's JSON from the book's `describe.py`, such as
   `server/src/horkos/files/describe.py`. A response a browser must never run, such as a
   download, is marked `SANDBOXED` from `server/src/horkos/server/middleware/security_headers.py`.
8. **Register it** with an `add_*_routes` function called from `add_routes` in
   `server/src/horkos/server/routes.py`, and add it to that module's table.
9. **Access.** Every route needs the token or a session; nothing joins `OPEN_ROUTES` in
   `server/src/horkos/server/middleware/access.py` without the reason it gives there.
10. **Body limits.** Bodies stop at `server.max_request_bytes`. A route that takes more is named
    in `add_post` and passed to `limits`, from `server/src/horkos/server/middleware/limits.py`,
    in `server/src/horkos/server/app.py`, as #54 did for the upload.
11. **Tests**, one danger each: the route set in `server/tests/server/test_routes.py`, 401
    without a credential, each status and code, retries and 412, as
    `server/tests/server/test_file_upload.py` does with `server/tests/server/file_kit.py`.
    Test-only routes live in `server/tests/server/kit.py`; a new security check gets its attack
    in `server/tests/server/test_security.py`.
12. **Docs**: the route in "The API" of the feature's reference page, such as
    `docs/reference/rooms.md`, and its codes in "Problems and fixes". Then `just code-map`.

## Done when

- `just server-test` passes, with the new route modules at 100% where the spec asks.
- `server/tests/server/test_routes.py` lists exactly the routes the app has.
- A live check against `horkos serve` with curl gives the statuses the docstring lists, as #48,
  #49 and #54 showed in their bodies.
