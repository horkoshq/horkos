---
title: Threads and messages
description: "Threads and messages: every room's main thread, threads opened for one topic, tags, permanent numbered messages and the files they attach, with horkos threads, horkos post, horkos read and the threads and messages API. The text rules, the threads and messages sections of horkos.yaml, how it's stored, and each problem with its fix."
---

# Threads and messages

A room's conversation happens in threads: every room starts with a main thread, you open more for single topics and complete them when they're done, and every message is a permanent, numbered post in exactly one thread, so anyone can read back exactly what was said, by whom and when.

1. **A thread is a conversation inside one room.** Every room has the thread `main` from the moment it's opened. Other threads are opened for one topic, completed when it's done, and reopened if it comes back.
2. **A message is one post in one thread:** text written by one person (or, from P1.4-2, one agent). It's numbered by the ledger and never changes.
3. **Threads are a book; messages are a log.** Threads are rebuilt from their events when the server starts, like rooms ([ADR-0010](../adr/0010-books-on-the-ledger.md)). Messages are never held in memory: they're read from the ledger a page at a time.

## A short tour

R-1 is the only active room, so `--room` can be left out. This project's `threads.tags` is `[frontend, backend, infra, release]`:

```console
$ horkos post "Kick-off: checkout redesign starts today."
Posted M-2 to R-1/main. Run horkos read --room R-1 --thread main to read the thread.

$ horkos threads new "Checkout API" --tag backend
Opened R-1/checkout-api, Checkout API. Run horkos post --room R-1 --thread checkout-api "<text>" to post in it.

$ printf 'Line one\n\n    code line\n' | horkos post --thread checkout-api
Posted M-4 to R-1/checkout-api. Run horkos read --room R-1 --thread checkout-api to read the thread.

$ horkos read --thread checkout-api
· M-4   15 Dec 2026 09:12  by dana (token)
  Line one

      code line

1 message in R-1/checkout-api, oldest first.

$ horkos threads tag checkout-api --add release --remove backend
Retagged R-1/checkout-api: release.

$ horkos threads complete checkout-api
Completed R-1/checkout-api. Run horkos threads reopen R-1/checkout-api to reopen it.

$ horkos post --thread checkout-api "late"
error: R-1/checkout-api is completed, so it takes no new message.
fix: reopen it first: horkos threads reopen R-1/checkout-api.
code: messages.thread-completed

$ horkos threads reopen checkout-api
Reopened R-1/checkout-api. Run horkos post --room R-1 --thread checkout-api "<text>" to post in it.
```

`horkos threads`, `horkos threads show <thread>` and `horkos read` read the ledger, so they work whether or not the server runs. The changes and `horkos post` go through the running server. `--room` defaults to the only active room; with none or several, the command refuses and names the active rooms. A thread is `checkout-api` with `--room`, or `R-1/checkout-api` alone, in any case. Every command takes `--json`. Exit codes: 0 done or unchanged, 1 no server or not found, 2 usage, 4 refused by a rule.

```text
horkos threads [--room R] [--all] [--tag T]...        open threads; --all adds completed ones
horkos threads show <thread> [--room R] [--limit 20]  one thread's facts and lifecycle history
horkos threads new <title> [--room R] [--id ID] [--tag T]...
horkos threads rename <thread> <title> [--room R]
horkos threads tag <thread> [--add T]... [--remove T]... [--room R]
horkos threads complete <thread> [--room R] [--reason R]
horkos threads reopen <thread> [--room R] [--reason R]
horkos post [TEXT] [--room R] [--thread T] [--file PATH]...   T defaults to main; TEXT or standard input
horkos read [--room R] [--thread T] [--limit 20] [--before M-1042]
```

## main

`main` is the room's own conversation. Every room has it, open, from the moment the room is opened. It isn't recorded as an event: a room's `main` is a rule, not a fact to store, so rooms opened before threads existed have one too.

- Its id is always `main`, because every main message's stream names it. Its title is `threads.main_title`, and changing that retitles `main` in every room at once.
- It can't be renamed, tagged, completed or reopened: `threads.main-fixed`. Open a thread for one topic instead.
- Its `created` stamp is the room's, and its revision is the seq of the room's `room.created`.

## Thread ids

An id is lowercase ASCII letters and digits in words joined by single hyphens, up to `threads.id_max_chars` characters: `checkout-api`. It's unique in its room forever, even after the thread is completed, because its messages' stream names it. `main` is reserved.

Give one with `--id`, or leave it out to have one made from the title: decompose it (NFKD), drop the accents, lowercase it, turn every run of other characters into one hyphen, trim hyphens, cut at the last hyphen that fits, and use `thread` when nothing is left or the result is `main`. When that id is taken, by an open or a completed thread, `-2`, `-3` and so on is added, cutting the base so the whole still fits. The made id is in the result.

| Title | Id |
| --- | --- |
| `Checkout API` | `checkout-api`, then `checkout-api-2` |
| `Café menu: v2!` | `cafe-menu-v2` |
| `42 answers` | `42-answers` |
| `🚀`, `Main` | `thread` |
| `Rewrite the checkout flow for mobile users today` | `rewrite-the-checkout-flow-for-mobile` |

A given id that's taken is refused with `threads.id-taken`. A given id is never changed silently.

## Tags

A tag is lowercase words joined by hyphens, 1 to 24 characters: `backend`. A thread carries at most `threads.max_tags`, stored sorted. `threads.tags` is the team's vocabulary: empty allows any tag; a list allows only those, and refuses another with `threads.unknown-tag`, naming the list. Only added tags are checked, so taking a tag off the list never untags a thread, and a retag that keeps it still works. The web app's thread list (P4.2-2) groups threads by tag.

## Statuses and actions

| Action | From `open` | From `completed` | On `main` | Reason by default |
| --- | --- | --- | --- | --- |
| open | a new thread, `open` | | | no |
| rename | renamed | renamed | `threads.main-fixed` | no |
| tag | retagged | retagged | `threads.main-fixed` | no |
| complete | completed | unchanged | `threads.main-fixed` | no |
| reopen | unchanged | open, if `max_open` allows | `threads.main-fixed` | no |

Unchanged means nothing is written, `"changed": false` and exit 0: "R-1/checkout-api is completed already." So is a rename to the same title, and a retag that changes nothing. A completed thread keeps its messages, can be read, renamed and tagged, and takes no message until it's reopened. In an ended room every action and post is refused (`threads.room-ended`, `messages.room-ended`); in a paused room everything works.

The order of checks for an action on a thread: (1) the text and the shape of each tag, 422; (2) the room exists, `rooms.not-found`; (3) the thread exists, `threads.not-found`; (4) `If-Match` names its revision, 412 `threads.changed`; (5) the room hasn't ended; (6) it isn't `main`; (7) already so: unchanged; (8) `max_open` on reopening, then the tag vocabulary, then `max_tags`; (9) a required reason; (10) write. Opening runs 1, 2, the retry check, 5, the id, 8, then writes. A post runs: the text rules; the attachment list by itself (its length, each reference's shape, no file twice); the room; the thread; the retry check; the room hasn't ended; the thread isn't completed; each file has a record in this room; write. The retry check comes before the statuses, so a retry of a post that landed just before its room ended still gets its message back.

## Messages

A message's id is `messages.id_prefix`, a hyphen and the seq of its ledger event: `M-1042`. The ledger numbers every event, only up, never reused, so a message needs no number of its own. Ids aren't consecutive, since other events take numbers in between: they're names, not counts. The prefix is display only: changing it changes how every message is shown, old ones included. Name a message as `M-1042`, `m-1042` or `1042`.

Messages are permanent: there's no edit and no delete. Post again to correct something. The author, `by`, is the operator's handle for the API and the CLI.

The text rules, in order, and why:

1. **NFC**, so text that looks the same is stored the same.
2. **Line endings** CRLF, a lone CR, U+2028 and U+2029 become one newline: a lone CR can overwrite a line in a terminal.
3. **Control and bidi characters are refused**, named by code point and line, tab and newline apart. ESC and the C1 controls start terminal sequences that can rewrite the screen, set the window title or write the clipboard; a bidi control makes text read differently from what it holds.
4. **Trim** blank lines at the start and end, and trailing spaces on each line. Indentation and inner blank lines stay: Markdown and code need them.
5. **Length:** 1 to `messages.max_chars` characters.

Text is Markdown as typed, stored and returned as it is. The server never renders it; the web app will (P4.2-1). `horkos read` re-checks every character as it prints and shows any the rules refuse as `[U+001B]`, so a ledger written by anything else still can't drive your terminal.

## Attachments

A [file](files.md) is uploaded to a room first, then a message attaches it by id, so a message never carries bytes, only the ids of files its room already holds:

```text
POST /api/rooms/R-2/files?name=checkout%20bug.png     the bytes     201 {"file": {"id": "F-1042", ...}}
POST /api/rooms/R-2/threads/checkout-api/messages
     {"text": "The retry path fails here.", "files": ["F-1042"]}   201 {"message": {..., "files": [...]}}
```

- **Two steps, never one.** A post carries ids, so the message routes keep the server's body limit, and an upload that fails never leaves half a message.
- **Same room only.** A message attaches only files of its own room: a room is the unit of access, quota and backups, and later of deletion (P5.9-4). Another room's file is refused with `messages.file-elsewhere`.
- **Permanent and exact.** A file record is permanent like a message, so the ids a message holds always name the same bytes, name and size. Nothing is copied into the message.
- **Text is still required:** every message says something, and an agent reads the text first.

`files` is a list of file references, each as the file routes take one: `F-1042`, `f-1042` or `1042`. It's kept in the order sent; missing or `[]` attaches none; at most `messages.max_files`, and each file once. Each attachment is shown as `GET /api/files/{file}` shows it, so a client shows it as it shows a room's file list.

### From the terminal

`horkos post --file` attaches files, `--file` given once per file. It does both steps for you, all or nothing:

```console
$ horkos post --thread checkout-api --file shot.png --file trace.txt "The retry path fails here."
Posted M-1050 to R-1/checkout-api with 2 files: F-1042 shot.png, F-1043 trace.txt. Run horkos read --room R-1 --thread checkout-api to read the thread.
```

1. **Every path is checked first,** before any request: it exists, is a regular file (not a folder, link or device), and can be read. If one isn't, the command names it and exits 2, and nothing is sent.
2. **The limits,** when the command reads `horkos.yaml`: each file within `files.max_bytes`, and the count within `messages.max_files`, refused in the server's own words before any upload.
3. **Each file is uploaded** in the order given, under its own name as on disk, streamed from disk with a fresh `Idempotency-Key`, and retried once if the connection drops, so it's never recorded twice.
4. **The message is posted once,** attaching every file in that order.

If an upload is refused, say a program given as a file, the command stops with the server's words, after the file's name, and posts nothing. The files uploaded before it stay as the room's files: `horkos files` lists them, each counts once toward the room's quota, and posting again attaches them without a second copy:

```console
$ horkos post --file shot.png --file tool.txt "Look"
error: tool.txt: The file looks like a program.
fix: send PNG, JPEG, GIF or WebP images, PDFs and UTF-8 text, the formats files.kinds keeps. The files uploaded before it stay in the room's files; post again to attach them.
code: files.format-refused
```

`horkos read` prints each file under its message's text, its name made safe as the text is. `horkos read --json` holds each file's JSON, with or without the server:

```console
$ horkos read --thread checkout-api
· M-1050  15 Dec 2026 15:10  by dana (token)
  The retry path fails here.
  ↳ F-1042  shot.png  ·  image, 48.2 KiB
  ↳ F-1043  trace.txt  ·  text, 2.1 KiB
```

A file no record names, in a ledger changed by hand, shows as `↳ F-1042  (no record)`, and as `{"id": "F-1042", "seq": 1042, "missing": true}` in JSON.

## The threads and messages sections

```yaml
threads:
  main_title: Main      # the title every room's main thread shows
  title_max_chars: 80
  id_max_chars: 40      # the longest thread id, from 8 to 64
  max_open: 50          # open threads per room, main included
  tags: []              # the allowed tags; empty allows any
  max_tags: 8           # tags per thread, from 0 to 32
  reason_max_chars: 500
  reason_required: []   # complete, reopen
messages:
  id_prefix: M          # message ids are M-1042
  max_chars: 20000      # the longest message, from 100 to 200000
  max_files: 10         # files one message attaches, from 0 to 50; 0 turns attachments off
```

| Field | What it is | What goes wrong when it's wrong |
| --- | --- | --- |
| `threads.main_title` | The title of every room's `main`. | One with a control character, or longer than `title_max_chars`, is refused when the config loads. |
| `threads.title_max_chars`, `reason_max_chars` | 10 to 200, and 20 to 2000. | Longer text is refused with `threads.bad-title` or `threads.bad-reason`. |
| `threads.id_max_chars` | 8 to 64. | Lowering it never renames a thread. |
| `threads.max_open` | At least 1, `main` included: 1 means `main` only. | Opening or reopening beyond it is refused, naming the open threads. Lowering it never completes one. |
| `threads.tags` | The allowed tags, each once. | An added tag outside it is `threads.unknown-tag`. |
| `threads.max_tags` | 0 to 32; 0 turns tags off. | Adding past it is `threads.too-many-tags`; removing always works. |
| `threads.reason_required` | Any of `complete` and `reopen`. | A listed change without a reason is `threads.reason-required`. |
| `messages.id_prefix` | 1 to 6 capital letters or digits, starting with a letter. | The same as `rooms.id_prefix` is refused when the config loads: `R-3` would name a room or a message. |
| `messages.max_chars` | 100 to 200000 characters. | The ledger takes at most 1 MiB per event, and a character at most 4 bytes, so the upper bound keeps every message well under it. |
| `messages.max_files` | 0 to 50 files per message; 0 turns attachments off. | More is `messages.too-many-files`. A message is read whole, and a page of 200 messages shows every attached file's record, hence the ceiling. |

Both sections are optional. The server reads them when it starts: restart it after a change.

## The API

Every route needs the access token or a browser session. `{room}` is a room's id or number; `{thread}` a thread id in any case.

| Method and path | Body | Success |
| --- | --- | --- |
| `GET /api/rooms/{room}/threads?status=open&tag=backend` | | 200 `{"threads", "counts", "max_open"}`: `main`, then open, then completed, the latest activity first. `tag` keeps threads with every tag given. |
| `POST /api/rooms/{room}/threads` | `{"title", "id"?, "tags"?}`, `Idempotency-Key` | 201 `{"thread"}`, `Location`, `ETag`; 200 on a retry |
| `GET /api/rooms/{room}/threads/{thread}` | | 200 `{"thread"}`, `ETag` |
| `GET .../threads/{thread}/history?limit&before` | | 200 `{"entries", "cursor"}`, newest first |
| `PATCH .../threads/{thread}` | `{"title"}` | 200 `{"thread", "changed"}` |
| `POST .../threads/{thread}/tags` | `{"add"?, "remove"?}`, at least one tag, none in both | 200 `{"thread", "changed"}` |
| `POST .../threads/{thread}/complete`, `/reopen` | `{"reason"?}` | 200 `{"thread", "changed"}` |
| `GET .../threads/{thread}/messages?limit&before` | | 200 `{"messages", "cursor"}`, newest first; `limit` 1 to 200, 50 by default |
| `POST .../threads/{thread}/messages` | `{"text", "files"?}`, `Idempotency-Key` | 201 `{"message"}`, `Location: /api/messages/M-1042`; 200 on a retry with the same text and files |
| `GET /api/messages/{message}` | | 200 `{"message"}` |

A thread's `revision`, its ETag, is the seq of its latest lifecycle event: posting never moves it, so a post never makes a rename fail with 412.

```json
{"room": "R-2", "id": "checkout-api", "ref": "R-2/checkout-api", "title": "Checkout API",
 "status": "open", "tags": ["backend"], "main": false,
 "created": {"at": "2026-12-15T14:02:11.204000Z", "by": "dana", "via": "token", "reason": null},
 "changed": {"at": "2026-12-15T14:02:11.204000Z", "by": "dana", "via": "token", "reason": null},
 "revision": 612, "last_message": {"id": "M-1042", "at": "2026-12-15T15:10:40.019000Z", "by": "dana"}}
```

```json
{"id": "M-1050", "seq": 1050, "room": "R-2", "thread": "checkout-api", "by": "dana",
 "via": "token", "at": "2026-12-15T15:10:40.019000Z", "text": "The retry path fails here.",
 "files": [{"id": "F-1042", "seq": 1042, "room": "R-2", "name": "checkout bug.png",
            "size": 48213, "kind": "image", "media_type": "image/png", "sha256": "…",
            "by": "dana", "via": "token", "at": "2026-12-15T15:09:58.551000Z",
            "content": "/api/files/F-1042/content"}]}
```

An attached file with no record, which only a ledger changed by hand can hold, is shown as `{"id": "F-1042", "seq": 1042, "missing": true}`.

## How it's stored

| Type | Stream | Payload |
| --- | --- | --- |
| `thread.opened` | `thread:R-2/checkout-api` | `room`, `thread`, `title`, `tags`, `via` |
| `thread.renamed` | same | `room`, `thread`, `title`, `previous`, `via` |
| `thread.tagged` | same | `room`, `thread`, `tags` (after), `added`, `removed`, `via` |
| `thread.completed`, `thread.reopened` | same | `room`, `thread`, `reason`, `via` |
| `message.posted` | `messages:R-2/checkout-api` | `room`, `thread`, `text`, `files`, `via` |

Each thread has two streams, its history and its messages, so each is read through the ledger's stream index alone; `main` has only messages. Messages aren't replayed at start, so a room with a million messages starts as fast as an empty one. Thread and room decisions share one lock, so no post commits after its room ended ([ADR-0011](../adr/0011-one-lock-for-a-rooms-books.md)). `horkos ledger list --type thread.` and `--type message.` show the events.

`message.posted` is at version 2: `files` holds the seqs of the attached files, in order, such as `[1042, 1043]`, and `[]` when there are none. Seqs, not ids, since the prefix is display only; not a copy of each record, since a record never changes. Messages posted before attachments are version 1, with no `files`: they're read as version 2 with `files: []`, and never rewritten ([Upgrades](ledger.md#upgrades)).

## What threads and messages don't do

- **No editing or deleting** a message: deleting a room's content is P5.9-4.
- **No downloading from the terminal:** `GET /api/files/{file}/content` downloads a file. **Attachments in the web app:** P4.2-1 and P4.2-2b.
- **No mentions or delivery to agents yet:** P1.5-1. **No agents posting yet:** P1.4-2.
- **No live updates yet:** P1.3-3.
- **No rendering on the server:** text is stored and returned as typed.

## Problems and fixes

| Code | What happened | Fix |
| --- | --- | --- |
| `threads.not-found` | The room has no thread by that id. | Run `horkos threads --room R-1 --all`. |
| `threads.changed` | `If-Match` named a revision the thread has moved past. | Reload the thread and decide again. |
| `threads.room-ended`, `messages.room-ended` | The room has ended. | An ended room stays for the record: read it, or open a new room. |
| `threads.main-fixed` | `main` can't be renamed, tagged, completed or reopened. | Open a thread for one topic. |
| `threads.id-taken` | The room has a thread with that id, open or completed. | Give another id, or leave it out to have one made. |
| `threads.key-reused`, `messages.key-reused` | An `Idempotency-Key` was sent again with a different request. | Send a new key for each new thread or message. |
| `threads.too-many-open` | One more open thread would pass `max_open`. | Complete a thread, or raise `threads.max_open`. |
| `threads.unknown-tag`, `threads.too-many-tags` | A tag outside `threads.tags`, or more than `max_tags`. | Use a listed tag, remove one, or change the config. |
| `threads.bad-title`, `bad-reason`, `bad-tag`, `bad-id` | Text or a shape that breaks a rule. | Send it again in the shape the error names. |
| `threads.reason-required` | `threads.reason_required` lists the change. | Pass `--reason`. |
| `threads.which-room` | `--room` was left out and the active room isn't one. | Pass `--room`, or name the thread as `R-1/checkout-api`. |
| `messages.thread-completed` | The thread is completed. | `horkos threads reopen R-1/checkout-api`, then post again. |
| `messages.bad-text` | The text is empty, too long, or holds a control character. | Remove the character the error names, by code point and line. |
| `messages.not-found` | No message has that id. | Use an id `horkos read` lists. |
| `messages.too-many-files` | The message attaches more than `messages.max_files` files, or that is 0. | Post the rest in another message, or raise `messages.max_files`. |
| `messages.unknown-file` | There's no file by that id to attach. | Upload it to the room first (`POST /api/rooms/R-1/files`), then attach the id it returns. |
| `messages.duplicate-file` | The message attaches a file twice, such as `F-12` and `12`. | Attach each file once. |
| `messages.file-elsewhere` | The file belongs to another room. | Upload it to this room, then attach the new id. |
| `threads.bad-history` | The server won't start: the thread events can't have happened. | Run `horkos ledger check`, and report the event's seq. |

Every code has its own section in [Errors](errors.md#threads). An upload `horkos post --file` makes can be refused with a `files.*` code too, such as `files.format-refused` or `files.room-full`: each is in [Errors](errors.md#files).
