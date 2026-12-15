---
name: add-a-log-event
description: Log something new as a registered event with its level, its fields and its context, holding facts and never what people typed. Use when code should write a log record no event covers yet, or a record needs a new field or a new context key.
---

# Add a log event

A log record is for the person debugging with nothing else to go on. Each event name is
registered once, with its level, its area and when it's written, and the log events page is
written from that registry, so the name is an API people can filter on.

## Read first

- [Writing logs](../../../CONTRIBUTING.md#writing-logs): levels, the message, `log_context`,
  logging an error once, and what never goes in a record.
- The registry, `server/src/horkos/logs/events.py`, and an area's rows to copy,
  `server/src/horkos/logs/file_events.py`.

## Steps

1. **Add the row** to the area's events module, such as
   `server/src/horkos/logs/file_events.py`: the dotted name, the level by what it means, and one
   line on when it's written and what its fields hold, ending with what it never holds.
2. **A new area** gets its own `_events.py` module, imported and registered with its area's
   logger name in `server/src/horkos/logs/events.py`, as rooms, threads and files are.
3. **Write it** with `event(...)`, its message and fields as Writing logs says: ids, sizes,
   counts and codes, never what it says a record must not hold.
4. **Enter `log_context(...)`** where the work starts, with the room, thread or file id it's
   about, as `server/src/horkos/server/file_routes.py` does; never pass those as fields.
5. **A new context key** joins `KEYS` in `server/src/horkos/logs/context.py`, as #54 added
   `file`, holding an id, and the `context` row in `docs/guides/logs.md`.
6. **An error** is logged once, where it's answered, with `log_error(...)`, its `affected` and
   its `action`, and the person is shown the error id, as `files.content_missing` is.
7. **A start event** joins the list of events a real start writes, in
   `server/tests/server/test_commands.py`, as #53 added `files.loaded`.
8. **Test it** with the `logs` fixture from `server/tests/conftest.py`: the event, its fields,
   and for an error its code, `affected` and `action`. Add a scan that no record holds the text
   people typed, as `server/tests/files/test_file_service.py` and
   `server/tests/threads/test_logs.py` do.
9. **Regenerate** `docs/reference/log-events.md` with
   `uv run --project server --locked python -m horkos.errors.docs`.

## Done when

- `just server-test` passes, with `HORKOS_LOG_STRICT=1` raising on an unregistered event.
- `just check-generated` passes for `docs/reference/log-events.md`.
- A scan of the records finds no name, text, query string or key.

## Mistakes seen before

- Code scanning read any variable called "secret" as one, and flagged a secret's name flowing to
  the console writer (#41). Names are built with `SecretName.parse`, and variables that hold a
  name aren't called secret; the alert was fixed, not dismissed.
