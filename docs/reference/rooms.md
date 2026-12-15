---
title: Rooms
description: "Rooms: open, rename, pause, resume and end a stretch of work, with horkos rooms and the /api/rooms routes. Each status and action, the rooms section of horkos.yaml, who did what and why, how it's stored, and each problem with its fix."
---

# Rooms

A room is one stretch of work between you and your agents, from the moment you open it to the moment you end it: you can name it, pause it so nothing runs in it, resume it, and end it for good, and Horkos records who did each and why, so a room's state is always rebuilt from its history and never guessed.

## A short tour

The server opens the first room when it first starts. Here, `rooms.max_active` is 1, the default, and `end` needs a reason, also the default:

```console
$ horkos rooms
✓ active   R-1  Room 1
    since 14 Dec 2026 18:28, by horkos (horkos)

1 room: 1 active, 0 paused.

$ horkos rooms new --title "Search tuning" --paused
Opened R-2, Search tuning, paused. Run horkos rooms resume R-2 to make it active.

$ horkos rooms rename 2 "Search ranking"
Renamed R-2 to Search ranking.

$ horkos rooms pause R-1 --reason "Waiting on the API keys"
Paused R-1, Room 1. Run horkos rooms resume R-1 to resume it.

$ horkos rooms resume r-2
Resumed R-2, Search ranking. Run horkos rooms pause R-2 to pause it.

$ horkos rooms end R-1 --reason "Merged into R-2"
End R-1, Room 1? An ended room can't be resumed or paused again. [y/N] y
Ended R-1, Room 1. Run horkos rooms show R-1 to read its history.

$ horkos rooms --all
✓ active   R-2  Search ranking
    since 14 Dec 2026 18:28, by dana (token)
· ended    R-1  Room 1
    since 14 Dec 2026 18:29, by dana (token)

2 rooms: 1 active, 0 paused, 1 ended.

$ horkos rooms show R-1
Room       R-1
Title      Room 1
Status     ended, since 14 Dec 2026 18:29, by dana (token): Merged into R-2
Opened     14 Dec 2026 18:28, by horkos (horkos)
Revision   6

History, newest first
· 6   14 Dec 2026 18:29  ended    by dana (token): Merged into R-2
· 4   14 Dec 2026 18:28  paused   by dana (token): Waiting on the API keys
✓ 1   14 Dec 2026 18:28  created  by horkos (horkos)
```

`horkos rooms` and `horkos rooms show` read the ledger, so they work whether or not the server runs. The changes go through the running server, the one writer of room events: with no server, they say `No server runs for this project.` and how to start one. Every command takes `--json`.

## Statuses

| Status | Means | Today | As later units land |
| --- | --- | --- | --- |
| `active` | Work happens here. | Shown as active. | Messages are delivered and agents' sessions run (P1.3-2, P1.5, P1.8-2). |
| `paused` | Nothing runs here until you resume it. Everything is kept. | Shown as paused. Nothing runs yet anyway. | Agents' sessions stop and ask timers stop (P1.8-2, P1.6-3). New messages are kept and delivered on resume (P1.3-2, P1.5-1). |
| `ended` | Finished for good, kept to read. | It can't be resumed or paused, and `horkos rooms` hides it unless you pass `--all`. | It takes no new threads or messages (P1.3-2). Its open asks are closed (P1.6). Its sessions end (P1.8-2). |

Pausing a room today records the status and nothing more: no agents run until P1.8.

## Actions

| Action | From `active` | From `paused` | From `ended` | Reason needed by default |
| --- | --- | --- | --- | --- |
| create | a new room, `active`, or `paused` when asked | | | no |
| rename | renamed | renamed | renamed | no |
| pause | paused | unchanged: `R-3 is paused already.` | refused: `rooms.ended` | no |
| resume | unchanged: `R-3 is active already.` | active, if under `max_active` | refused: `rooms.ended` | no |
| end | ended | ended | unchanged: `R-3 has ended already.` | yes |

Unchanged means a 200 response with `"changed": false`, exit 0 in the CLI, and nothing written: a retried pause is harmless. An ended room can be renamed, so the record can carry a better name; nothing else changes it. There's no delete and no reopening: start a new room instead.

**The order of checks.** A request with two problems always gets the same answer, because the checks run in this order:

1. The body is valid: the text rules below, or `422 rooms.bad-title` or `rooms.bad-reason`. A body that isn't a JSON object, has an unknown key or a value of the wrong type is `400 request.bad`.
2. The room exists, or `404 rooms.not-found`.
3. `If-Match`, when sent, names the room's revision, or `412 rooms.changed`.
4. The action is allowed from this status, or `409 rooms.ended`.
5. The room is already in that state: unchanged, 200, nothing written.
6. Resuming beyond `max_active` is `409 rooms.too-many-active`.
7. A required reason is missing: `422 rooms.reason-required`.
8. The change is written.

Creating a room runs 1, then the retry check (see the API), then 6 unless it's opened paused, then writes.

**Titles and reasons** follow the same rules, in order: normalised to Unicode NFC, so titles that look the same are stored the same; refused if they hold a control character (other than tab, newline and carriage return, which count as spaces) or a bidirectional control, U+202A to U+202E or U+2066 to U+2069, which can make text read differently from what it holds; every run of whitespace collapsed to one space and the ends trimmed, so each is one line; and refused when empty or longer than the limit, counted in characters (an emoji is one). A rename to the same title is unchanged. Titles needn't be unique: the id is.

## Ids, and finding a room

A room's id is the prefix, a hyphen and its number: `R-3`. Numbers come from the ledger's `room` sequence, only go up, and are never reused. Name a room by its id (`R-3`), its id in any case (`r-3`), or its number alone (`3`). These can never point at two rooms. Anything else is `rooms.not-found`: there's no fuzzy match, and `horkos rooms --all` lists every room.

Changing `rooms.id_prefix` names new rooms only. Old rooms keep their ids, and both still work: after a change to `ROOM`, `R-3` and `ROOM-4` both resolve, and so do `3` and `4`.

## The rooms section

Every field is optional:

```yaml
rooms:
  id_prefix: R                 # room ids are R-1, R-2...
  default_title: Room {number} # the title of a room opened without one
  title_max_chars: 80
  reason_max_chars: 500
  max_active: 1                # how many rooms can be active at once
  start_with_one: true         # open the first room when the server first starts
  reason_required: [end]       # which changes need a reason: pause, resume, end
```

| Field | What it is | What goes wrong when it's wrong |
| --- | --- | --- |
| `id_prefix` | The letters before the number: 1 to 6 capital letters or digits, starting with a letter. | Lowercase or a hyphen is refused when the config loads. A change names only new rooms. |
| `default_title` | The title of a room opened without one. `{number}` is the room's number and `{date}` the day it was opened, in the server's local time, as `YYYY-MM-DD`. Filled in once: changing it never retitles old rooms. | Any other `{...}`, or a stray brace, is refused. So is a default that, with the longest possible number (19 digits), wouldn't fit `title_max_chars`: the error names both keys. |
| `title_max_chars` | The longest title, from 10 to 200. | Titles over it are refused with `rooms.bad-title`. |
| `reason_max_chars` | The longest reason, from 20 to 2000. | Reasons over it are refused with `rooms.bad-reason`. |
| `max_active` | How many rooms can be active at once, at least 1. From P1.8, each active room runs a session for every agent, so this keeps seats, rate limits and cost in hand. | Too low, and opening an active room or resuming one is refused, naming the active rooms. Lowering it never pauses a room: the server logs `rooms.over_limit` at start. |
| `start_with_one` | Open the first room, by `horkos`, when the server first starts. Once per ledger, ever: ending every room never brings it back. | Set to `false`, the room is empty until you run `horkos rooms new`. |
| `reason_required` | The changes that must give a reason: any of `pause`, `resume` and `end`, each once. A reason is always allowed, and recorded when given. | A listed change without a reason is refused with `rooms.reason-required`. |

`HORKOS_ROOMS__MAX_ACTIVE=2` overrides `max_active` for one run, as any setting can be. `reason_required` is a list, so it can't be set from the environment. The server reads the section when it starts: restart it after a change.

## Who and why

Every change records a stamp: `at`, the time; `by`, who did it; `via`, how they were signed in; and `reason`, the text given or none. `by` is the operator's handle from `operator.handle` for anything done with the access token or a browser session, since only the operator holds those, and `horkos` for what the server does itself, such as opening the first room. From P4.14-2, with named operators, it's the person. `via` is `token` for the CLI and any program using the token, `session:<8 hex>` for a browser session, and `horkos` for the server. It never holds a credential.

A room's `created` stamp says who opened it; its `changed` stamp is its last change of status, creation included. `horkos rooms show` and `GET /api/rooms/{room}/history` give every change, newest first.

## The API

Every route needs the access token or a browser session, as `Authorization: Bearer`: see [Signing in](../guides/signing-in.md). `{room}` is an id in any case, or a number.

| Method and path | Body | Success |
| --- | --- | --- |
| `GET /api/rooms?status=active&status=paused` | | 200 `{"rooms": [...], "counts": {"active": 1, "paused": 0, "ended": 2}, "max_active": 1}`. With no `status`, every room: active, then paused, then ended, the latest change first within each. |
| `POST /api/rooms` | `{"title"?: str, "paused"?: bool}` | 201 `{"room": ...}` with `Location: /api/rooms/R-4` and `ETag`; 200 on a retried key |
| `GET /api/rooms/{room}` | | 200 `{"room": ...}` with `ETag` |
| `GET /api/rooms/{room}/history?limit=50&before=<seq>` | | 200 `{"entries": [...], "cursor": <seq or null>}`: each `seq`, `at`, `type`, `by`, `via`, `reason`, and `title` and `previous` for a rename. `limit` is 1 to 200; pass `cursor` as `before` for the next page. |
| `PATCH /api/rooms/{room}` | `{"title": str}` | 200 `{"room": ..., "changed": bool}` |
| `POST /api/rooms/{room}/pause`, `/resume`, `/end` | `{"reason"?: str}` or none | 200 `{"room": ..., "changed": bool}` |

A room as JSON:

```json
{
  "id": "R-4", "number": 4, "title": "Checkout redesign", "status": "paused",
  "created": {"at": "2026-12-14T14:02:11.204000Z", "by": "dana", "via": "token", "reason": null},
  "changed": {"at": "2026-12-14T17:40:03.918000Z", "by": "dana", "via": "session:3fa2b1c9",
              "reason": "Waiting on the payment provider's sandbox keys"},
  "revision": 418
}
```

A refusal is a problem detail (RFC 9457) with its `code`, a `detail` saying what happened, and a `fix`. A 412 adds the room's current `revision`; `rooms.too-many-active` adds `active`, the active rooms' ids.

**Stale views: `If-Match`.** `revision` is the seq of the room's latest event, and every response holding one room sends it as a strong `ETag`, such as `"418"`. Send it back as `If-Match` with a change, and if the room has changed since, the change is refused with `412 rooms.changed` instead of applied: reload the room and decide again. `If-Match` is optional; `*` matches any room, and a weak tag never matches (RFC 9110, section 13.1.1).

**Retries: `Idempotency-Key`.** `POST /api/rooms` takes an optional `Idempotency-Key` header of 1 to 64 visible ASCII characters. A retry with the same key gives back the room it opened, with 200 instead of 201, and writes nothing, even after a restart. The same key with a different title or `paused` is `409 rooms.key-reused`; a retry with no title matches a room titled by default. `horkos rooms new` sends a new random key each run, so its own retry is safe. The header comes from an IETF Internet-Draft, not an RFC: draft-ietf-httpapi-idempotency-key-header, revision -09 of 21 Nov 2026. That draft suggests 422 for a reused key; Horkos answers 409, as for its other conflicts with a room's state.

## How it's stored

Rooms are computed, never stored: a room's state is the result of its events in the [ledger](ledger.md). The server rebuilds its rooms from them at start, and `horkos rooms` rebuilds them the same way, so the two always agree. Each event is in the stream `room:<id>`, its actor is `by`, and its payload always has `via`:

| Type | Example payload |
| --- | --- |
| `room.created` | `{"id": "R-4", "number": 4, "title": "Checkout redesign", "status": "active", "via": "token"}` |
| `room.renamed` | `{"title": "Checkout redesign v2", "previous": "Checkout redesign", "via": "session:3fa2b1c9"}` |
| `room.paused` | `{"reason": "Waiting on the payment provider's sandbox keys", "via": "token"}` |
| `room.resumed` | `{"reason": null, "via": "token"}` |
| `room.ended` | `{"reason": "Shipped in 2.4", "via": "token"}` |

`room.created` carries the key `rooms.first-room` for the room the server opens itself, or `rooms.create:<Idempotency-Key>` when a request sent one. List every room event with `horkos ledger list --type room.`.

The ledger keeps the words; the log keeps the facts. Titles and reasons are what people typed, so no log record holds one: records such as `rooms.paused` name the room by its id, and a reason only as `has_reason`. See [Log events](log-events.md).

## What rooms don't do

- **No delete.** An ended room stays for the record. Deleting a room's content is P5.9-4.
- **No reopening.** Open a new room instead.
- **No agents run yet.** Pausing and ending record the status; agent sessions follow it from P1.8-2.
- **No agents or repos of their own.** Every room shares the agents and repos in `horkos.yaml`.
- **Not a permission boundary.** Anyone with the access token or a browser session can act on any room.

## Problems and fixes

| Code | What happened | Fix |
| --- | --- | --- |
| `rooms.not-found` | No room has that id or number. | Run `horkos rooms --all` and use an id or number it lists. |
| `rooms.ended` | The room has ended, so it can't be paused or resumed. | Open a new room with `horkos rooms new`. |
| `rooms.too-many-active` | One more active room would pass `max_active`. | Pause or end an active room, open the room with `--paused`, or raise `rooms.max_active` and restart the server. |
| `rooms.changed` | `If-Match` named a revision the room has moved past. | Reload the room and decide again. |
| `rooms.key-reused` | An `Idempotency-Key` was sent again with a different title or `paused`. | Send a new key for each new room. |
| `rooms.bad-title`, `rooms.bad-reason` | The text is empty, too long, or holds a control character. | Send shorter text, typed again by hand. |
| `rooms.reason-required` | `rooms.reason_required` lists the change, and no reason was given. | Pass `--reason`, or answer the question in a terminal. |
| `rooms.bad-history` | The server won't start: the ledger's room events can't have happened. | Run `horkos ledger check`, and report the event's seq: Horkos never guesses a room's state. |

Every code has its own section in [Errors](errors.md#rooms).
