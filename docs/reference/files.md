---
title: Files
description: "Files: screenshots, logs and PDFs handed to a room, kept once by their bytes and recorded in the ledger. Formats and names, sizes and quotas, the files section of horkos.yaml, uploading and downloading, attachments, horkos files and horkos files check, backups, how it's stored, and each problem with its fix."
---

# Files

A file is something a person or an agent hands the room, such as a screenshot, a log or a PDF: it's kept once by its bytes, recorded in the ledger with who sent it and under what name, attached to messages by id, and always handed back as a download, never run.

This page covers what a file is, what Horkos keeps, the limits, the routes, the commands and how it's all stored. Attachments are owned by [Threads and messages](threads.md#attachments), backups by [Backups](../guides/backups.md#files), and each error code and config key has its full entry in [Errors](errors.md#files) and [Configuration](configuration.md#files).

## A short tour

R-1 is the only active room, so `--room` can be left out:

```console
$ horkos post --file shot.png --file trace.txt "The retry path fails here."
Posted M-4 to R-1/main with 2 files: F-2 shot.png, F-3 trace.txt. Run horkos read --room R-1 --thread main to read the thread.

$ horkos read
· M-4   15 Dec 2026 19:39  by dana (token)
  The retry path fails here.
  ↳ F-2  shot.png  ·  image, 187.8 KiB
  ↳ F-3  trace.txt  ·  text, 3.6 KiB

1 message in R-1/main, oldest first.

$ horkos files
· F-3   trace.txt  3.6 KiB    text   by dana (token), 15 Dec 2026 19:39
· F-2   shot.png   187.8 KiB  image  by dana (token), 15 Dec 2026 19:39

R-1 holds 2 files, 191.4 KiB of its 1 GiB quota (0.0%).

$ horkos files check
Checked 2 recorded files (191.4 KiB), every byte hashed: all whole.
```

The same through the API. The token is read from its file, as [Signing in](../guides/signing-in.md#scripts-and-curl) says. Here the same bytes go up under another name, so they're a new record that costs the room no space, and `curl -I` asks for the download's headers alone:

```console
$ TOKEN=$(cat "$(horkos token path)")
$ curl -i -H "Authorization: Bearer $TOKEN" -H "Idempotency-Key: 7f3c9a2e" --data-binary @shot.png "http://127.0.0.1:8787/api/rooms/R-1/files?name=checkout%20bug.png"
HTTP/1.1 201 Created
Location: /api/files/F-5
Content-Type: application/json; charset=utf-8
Content-Length: 318
Date: Wed, 16 Dec 2026 00:39:31 GMT
X-Request-Id: 8c35ae520ddb6bb20d8d890e5001fe95
Content-Security-Policy: default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'
X-Content-Type-Options: nosniff
Referrer-Policy: no-referrer
Cross-Origin-Opener-Policy: same-origin
Cross-Origin-Resource-Policy: same-origin
Permissions-Policy: accelerometer=(), autoplay=(), bluetooth=(), camera=(), display-capture=(), geolocation=(), gyroscope=(), hid=(), magnetometer=(), microphone=(), midi=(), payment=(), serial=(), usb=(), xr-spatial-tracking=()
Cache-Control: no-store

{"file": {"id": "F-5", "seq": 5, "room": "R-1", "name": "checkout bug.png", "size": 192323, "kind": "image", "media_type": "image/png", "sha256": "cc94e885…", …}}

$ curl -I -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8787/api/files/F-5/content
HTTP/1.1 200 OK
Content-Type: image/png
Content-Length: 192323
Content-Disposition: attachment; filename="checkout bug.png"; filename*=UTF-8''checkout%20bug.png
Content-Digest: sha-256=:zJTohThhRxDP/8qi1wmjF6PY+Wjn3zzErzy6OB7q9NY=:
Accept-Ranges: none
Date: Wed, 16 Dec 2026 00:39:31 GMT
X-Request-Id: bddd3c91842dd3f95b3ed809e9a4d067
Content-Security-Policy: default-src 'none'; sandbox
X-Content-Type-Options: nosniff
Referrer-Policy: no-referrer
Cross-Origin-Opener-Policy: same-origin
Cross-Origin-Resource-Policy: same-origin
Permissions-Policy: accelerometer=(), autoplay=(), bluetooth=(), camera=(), display-capture=(), geolocation=(), gyroscope=(), hid=(), magnetometer=(), microphone=(), midi=(), payment=(), serial=(), usb=(), xr-spatial-tracking=()
Cache-Control: no-store
```

## What a file is

- **Bytes and a record.** The bytes are kept once, named by their SHA-256. The record, a `file.uploaded` event in the [ledger](ledger.md), says which room holds the file, who sent it and when, under what name, its kind and its media type. Two uploads of the same bytes share one stored copy, in one room or in several. A file belongs to a room only once its record is written: bytes alone belong to no one.
- **Ids.** A file's id is `files.id_prefix`, a hyphen and the seq of its `file.uploaded` event: `F-1042`. The seq is the id, so ids aren't consecutive: other events take numbers in between. The prefix is display only, as it is for messages: changing it changes how every file is shown, old ones included. Name a file as `F-1042`, `f-1042` or `1042`.
- **Permanent.** A record never changes: there's no rename and no delete, so an id always names the same bytes, name and size. Deleting a room's content is P5.9-4.

```mermaid
flowchart LR
    accTitle: The life of a file
    accDescr {
        A file is uploaded to a room. Its bytes are checked and kept once in the state folder,
        and its record is written to the ledger. A message then attaches it by id. Anyone with
        access downloads it, always as an attachment. A backup holds it with the ledger that
        records it.
    }
    upload["Uploaded to a room"] --> kept["Kept by its SHA-256, recorded in the ledger"]
    kept --> attached["Attached to a message by id"]
    kept --> downloaded["Downloaded as an attachment"]
    kept --> backed["Held in a backup with its ledger"]
```

## Formats and names

Horkos tells a file's format from its bytes, never from its name or the Content-Type the sender claims. A file is the first format whose signature its first bytes match; with none, it's text when the whole file is strict UTF-8:

| Format | Kind | Kept as | Its name ends in |
| --- | --- | --- | --- |
| PNG | `image` | `image/png` | `.png` |
| JPEG | `image` | `image/jpeg` | `.jpg` or `.jpeg` |
| GIF, 87a and 89a | `image` | `image/gif` | `.gif` |
| WebP | `image` | `image/webp` | `.webp` |
| PDF | `pdf` | `application/pdf` | `.pdf` |
| UTF-8 text, with or without a BOM | `text` | `text/plain; charset=utf-8` | anything, or nothing |

`files.kinds` chooses which of `image`, `pdf` and `text` a project keeps. A kind left out is refused with `files.format-refused`, and turning one off later never removes a file already kept.

**Text** is plain text, Markdown, JSON, YAML, CSV, logs and source code: anything in strict UTF-8 with no control character but tab, newline, carriage return and form feed, and no bidirectional control. **HTML, SVG and any other text are kept as plain text**, `text/plain; charset=utf-8`, and never as `text/html` or `image/svg+xml`. Nothing a person uploads can be run by a browser: a page with a script in it is kept, and handed back, as the characters it holds.

**Anything else is refused** with `files.format-refused`, saying what it looks like: a ZIP archive, a program, text that isn't UTF-8, or text holding a character plain text can't hold, by code point and line:

```text
The file looks like a program.
The file is text that isn't UTF-8.
```

**Names** are shown, and used as the download name. They never name a file on disk, so `:` and `?` are fine. In this order, a name is:

1. normalised to NFC, so a decomposed é becomes the one character;
2. refused if it holds a control character or a bidirectional control, named by code point: a bidi override can make `exe.png` show as `png.exe`;
3. trimmed of whitespace at both ends, inner spaces kept;
4. refused if it holds a `/` or a `\`, rather than silently keeping the last part;
5. refused if it's empty, `.` or `..`;
6. refused if it's longer than `files.name_max_chars` characters.

Each is `files.bad-name`. Once the format is told, an image's or a PDF's name must end in its format's ending, in any case, or it's `files.name-mismatch`: a name that says one format and holds another is how people are tricked into opening the wrong thing. A PNG sent as `shot.pdf` gets `shot.pdf holds a PNG.` and the fix `rename it shot.png, or upload the PDF you meant.`

## Sizes and quotas

- **One file:** `files.max_bytes`, 25 MiB by default. It's checked against the upload's Content-Length before a byte is read, and again as the bytes arrive, so a file too large costs neither disk nor time: `files.too-large`.
- **One room:** `files.room_quota_bytes`, 1 GiB by default, and at least `max_bytes`. A room's usage counts each distinct file once, so the same bytes uploaded again, under any name, cost nothing more. Lowering the quota never removes a file: a room over its new quota takes no new file until it's back under.
- **One message:** `messages.max_files`, 10 by default, is how many files one message attaches; 0 turns attachments off.

`horkos files` ends with the room's usage, `R-1 holds 2 files, 191.4 KiB of its 1 GiB quota (0.0%).`, and `GET /api/rooms/{room}/files` gives it as `usage`. A file that doesn't fit is `files.room-full`, which gives the usage, the quota and the size, here with `files.room_quota_bytes` at 1 MiB:

```text
R-1 holds 0.9756 MiB (1022953 bytes) of files.room_quota_bytes, 1 MiB (1048576 bytes), so this file, 0.1907 MiB (200000 bytes), doesn't fit.
```

## The files section

Every field is optional:

| Key | Default | What it is |
| --- | --- | --- |
| [`files.max_bytes`](configuration.md#filesmax_bytes) | `26214400` (25 MiB) | The largest file kept, from 1 KiB to 1 GiB. |
| [`files.kinds`](configuration.md#fileskinds) | `[image, pdf, text]` | Which kinds are kept, each once, at least one. |
| [`files.name_max_chars`](configuration.md#filesname_max_chars) | `120` | The longest name, in characters, from 16 to 255. |
| [`files.room_quota_bytes`](configuration.md#filesroom_quota_bytes) | `1073741824` (1 GiB) | What one room may hold, from 1 MiB to 1 TiB, and at least `max_bytes`. |
| [`files.id_prefix`](configuration.md#filesid_prefix) | `F` | The letters before each id: 1 to 6 capital letters or digits, starting with a letter, and neither `rooms.id_prefix` nor `messages.id_prefix`. |
| [`messages.max_files`](configuration.md#messagesmax_files) | `10` | Files one message attaches, from 0 to 50; 0 turns attachments off. |

The server reads them when it starts: restart it after a change. `HORKOS_FILES__MAX_BYTES` and the like override a key for one run; `files.kinds` is a list, so it can't be set from the environment.

## Uploading and downloading

Every route needs the access token or a browser session. `{room}` is a room's id or number; `{file}` is a file's id in any case, or its number.

| Method and path | Body | Success |
| --- | --- | --- |
| `POST /api/rooms/{room}/files?name=<name>` | the file's bytes, with a Content-Length; `Idempotency-Key` | 201 `{"file"}` with `Location: /api/files/F-1042`; 200 when nothing changed |
| `GET /api/rooms/{room}/files?limit&before` | | 200 `{"files", "cursor", "usage": {"bytes", "quota"}}`, newest first; `limit` 1 to 200, 50 by default; pass `cursor` as `before` for the next page |
| `GET /api/files/{file}` | | 200 `{"file"}` |
| `GET /api/files/{file}/content` | | 200, the bytes as a download; `HEAD` gives the headers alone |

The body is the raw bytes, one file per request: no form data. The name is a query parameter, percent-encoded, so any UTF-8 name fits. The request's Content-Type is ignored. An ended room still lists its files, and its files still download: reading always works.

**An upload's order of checks.** A request with two problems always gets the same answer, because the checks run in this order:

1. The name: none is `422 files.bad-name`, `The upload has no name.`; otherwise the name rules above, `422 files.bad-name`.
2. The `Idempotency-Key`'s shape, when sent: 1 to 64 visible ASCII characters, or `400 request.bad`.
3. The length: no Content-Length, as with a chunked body, is `411 files.length-required`; one over `files.max_bytes` is `413 files.too-large`.
4. The room, from its usage and status now: `404 rooms.not-found`, `409 files.room-ended` or `413 files.room-full`. An `Idempotency-Key` that made a record of this room and this length skips the status and the quota, so its retry reaches step 6.
5. The bytes, streamed into the store and checked as they arrive: `422 files.empty`, `415 files.format-refused`, `422 files.name-mismatch` or `507 files.disk-full`. A body shorter than its Content-Length is `400 files.incomplete`, and nothing of it is kept.
6. The record, decided under the room lock: the room, the retry check, the room's status, the same file already there, and the quota again. Only this step counts: two uploads can both pass step 4, and one still be refused here.

Steps 1 to 4 run before any byte of the body is read, so an upload that can't be kept is refused before it costs disk or time. Bytes kept for an upload that step 6 then refuses belong to no record, and the server removes them at its next start.

**Retries.** Send an `Idempotency-Key` and a retry is safe: the same key, room, bytes and name gives back the record it made, with 200, and writes nothing. The same key with a different room, file or name is `409 files.key-reused`. That holds even after the room has ended or filled: the key skips step 4's checks, and step 6 answers. Without a key, the same bytes under the same name in the same room also give 200 with the record already there, such as `F-2`. Step 4 can't know the bytes yet, though, so it counts the file's whole size: sent again to a room without the space for it, the same file is refused with `files.room-full`.

**A download's headers.** Every download is a download, never a page:

| Header | Value | Why |
| --- | --- | --- |
| `Content-Type` | the record's media type | Told from the bytes: `text/plain; charset=utf-8` for all text, HTML and SVG included. |
| `Content-Disposition` | `attachment; filename="<fallback>"; filename*=UTF-8''<name>` | The browser saves the file. `filename*` carries the real name; `filename` is the name in plain ASCII for older clients: accents dropped, and any other character outside printable ASCII, and each `"`, `\` and `;`, replaced with `_`. |
| `Content-Digest` | `sha-256=:<base64>:` | The record's SHA-256, so any client can check the bytes it got. |
| `Accept-Ranges` | `none` | There are no partial downloads. |
| `Content-Security-Policy` | `default-src 'none'; sandbox` | Even a file opened in place loads nothing, runs no script and can't act as the room. |
| `X-Content-Type-Options` | `nosniff` | The browser never guesses another type. |
| `Cache-Control` | `no-store` | No cache keeps a copy. |

**Why there's no inline mode.** The API takes a Bearer token, never a cookie, so a browser can't load `/api/files/...` from an `<img>` tag anyway. The web app fetches the bytes with its token and shows them from a blob, so every response can be an attachment, always.

## Attachments

A file is uploaded to a room first, then a message attaches it by id, as `{"text": "The retry path fails here.", "files": ["F-5"]}` posted to `POST /api/rooms/{room}/threads/{thread}/messages`: a message never carries bytes. A message attaches only its own room's files, at most `messages.max_files`, each once. `horkos post --file` does both steps for you, all or nothing. [Threads and messages](threads.md#attachments) has the details.

## From the terminal

**`horkos post --file`** checks every path, uploads each file, then posts the message attaching them: see [Threads and messages](threads.md#from-the-terminal).

**`horkos files`** lists a room's files, newest first. Each line gives the id, the name made safe to print, the size, the kind, and who uploaded it and when, in local time. The last line is the room's usage, counting each distinct file once, as the quota does: the same bytes under two names are two lines and one file. `--room` defaults to the only active room. `--limit` is 1 to 200, 20 by default; when there are more, a line above the list names the `--before` that shows the page before. Here, after `page.html` was uploaded too:

```console
$ horkos files --limit 2
Older files in R-1. Run horkos files --room R-1 --before F-5 to see them.
· F-6   page.html         52 B       text   by dana (token), 15 Dec 2026 19:39
· F-5   checkout bug.png  187.8 KiB  image  by dana (token), 15 Dec 2026 19:39

R-1 holds 3 files, 191.5 KiB of its 1 GiB quota (0.0%).
```

`--json` gives `room`, `files` (each as `GET /api/files/{file}` shows it), `usage` with `bytes` and `quota`, and `before`, the id to pass for the next page or `null`. It reads the ledger, with or without the server, and takes the quota from the `horkos.yaml` it reads.

**`horkos files check`** checks every file the ledger records against the store, each distinct file once:

| Finding | What it means | Is it a problem |
| --- | --- | --- |
| missing | No regular file at its place in `files/sha256/`, or one that can't be read. Its downloads answer `files.content-missing`, and backups leave it out. | Yes |
| damaged | Its bytes no longer hash to its name, or its size isn't the record's. | Yes |
| unrecorded | A stored file no record names: the bytes of a refused or unfinished upload. The server removes it at its next start. | No, a note |
| in progress | A part in `files/incoming/`: an upload being written while the server runs, or a leftover its next start clears. | No, a note |

With the server stopped, the PNG's bytes moved away and an upload's leftovers in place:

```console
$ horkos files check
✗ missing   F-2 and F-5 (R-1): missing from files/sha256/.
    named shot.png, checkout bug.png
· note      1 stored file no record names, 13 B: the bytes of refused or unfinished uploads. The server removes them at its next start.
· note      1 part in files/incoming/: uploads in progress while the server runs; stopped, leftovers its next start clears.
error: 1 of 4 recorded files has problems, every byte hashed.
fix: restore a backup that holds them, with horkos restore; horkos backup show lists what a backup holds.
```

Each problem names every id that points at those bytes, their rooms and their names. Without `--quick`, every file is read once and hashed; with it, only its presence and size are checked, which is fast on a large store, but a file of the right size whose bytes changed passes. The exit code is 0 when nothing is missing or damaged, notes or not, and 1 when anything is. `--json` gives `ok`, `mode` (`full` or `quick`), `recorded`, `bytes`, `missing` and `damaged` (each a `sha256` and its `files`), `unrecorded` with `count` and `bytes`, and `in_progress`. It's read-only, safe with the server running or stopped: it never writes, moves or removes anything, and never follows a link.

**Downloading from the terminal.** There's no command for it: use the route. `curl -OJ` saves the file under the name `Content-Disposition` gives, and `-sS` hides the progress meter but not errors:

```console
$ curl -sS -OJ -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8787/api/files/F-5/content
$ ls
checkout bug.png
```

## Backups

A backup holds exactly the files its own ledger records, each once by its SHA-256, so a restore puts back a ledger and every file it names together. A recorded file that's missing or damaged is left out and reported, and the backup is still made: one lost file never leaves the room with no backup at all. A restore puts the files back, and takes any the backup lacks from this state folder when the same bytes are there. [Backups](../guides/backups.md#files) has the details.

## How it's stored

**On disk,** in the `files/` folder of the state folder, as [State folder](state-folder.md#whats-in-it) lists it:

```text
files/
  sha256/
    cc/
      cc94e88538614710cfffcaa2d709a317a3d8f968e7df3cc4af3cba381eeaf4d6
  incoming/
    7c1e0b9a4f2d.part     an upload being written; never a stored file
```

A stored file's name is its SHA-256, in a folder named by its first two digits, so no name a person typed ever touches the disk. An upload is written to `incoming/` and moved into `sha256/` only once it's whole and checked, so a stored file is always a whole one. Every folder and file there is readable by you alone. Never edit or delete a file in `sha256/` while a server runs.

**In the ledger,** each record is one event. One stream per room, so a room's files are read through the ledger's stream index alone. The actor is `by`:

| Type | Stream | Payload |
| --- | --- | --- |
| `file.uploaded` | `files:R-1` | `room`, `sha256`, `size`, `kind`, `media_type`, `name`, `via` |

```json
{"room": "R-1", "sha256": "cc94e885…", "size": 192323, "kind": "image",
 "media_type": "image/png", "name": "checkout bug.png", "via": "token"}
```

`file.uploaded` is at version 1. It carries the key `files.upload:<Idempotency-Key>` when the request sent one. List the events with `horkos ledger list --type file.`.

**At start,** the server:

1. opens the store, which clears `incoming/` (`files.incoming_cleared`) and, on Windows with long paths off, refuses to start if its longest paths wouldn't fit (`state.path-too-long`);
2. rebuilds the files from the `file.*` events; a history that can't have happened stops the start with `files.bad-history` and the event's seq;
3. removes every stored file no record names, and logs `files.swept` with the count and the bytes;
4. counts the recorded files missing from `files/sha256/`, logs `files.missing` once with the count, and starts anyway: one lost file never takes the room down. Their downloads answer 404;
5. logs `files.loaded`: how many files, in how many rooms, and the bytes they name.

The sweep runs only at start because an upload's bytes are kept before its record is written. While the server runs, a stored file with no record may be an upload about to be recorded, so removing it then could break that upload. At start the state folder's lock is held and nothing is uploading. Nothing else removes a stored file.

**Logs** name a file by its id, size and kind, never by its name: a name is what a person typed, and the server never logs a query string. `files.stored`, `files.recorded`, `files.refused`, `files.upload_refused` and `files.content_missing` are among them: see [Log events](log-events.md).

## What files don't do

- **No delete or rename.** A record is permanent; deleting a room's content is P5.9-4.
- **No inline display or partial downloads.** Every download is a whole attachment, by design.
- **No resumed uploads.** A cut upload is `files.incomplete`: send the whole file again.
- **No checking an image or a PDF whole.** The format is told from the first bytes, so a damaged PNG is kept as a PNG. It's safe because it's only ever a download.
- **No virus scanning.**
- **No download command.** Use `curl -sS -OJ`, as above.
- **No previews in the CLI.** The web app will show them: P4.2-1 and P4.2-2b.

## Problems and fixes

| Code | What happened | Fix |
| --- | --- | --- |
| `files.too-large` | The file is larger than `files.max_bytes`. Nothing of it was kept. | Send a smaller file, or raise `files.max_bytes` and restart the server. |
| `files.empty`, `files.incomplete` | The upload held no bytes, or ended before its Content-Length. Nothing was kept. | Check the file holds something, then send the whole file again. |
| `files.format-refused` | The bytes aren't a format Horkos keeps, or `files.kinds` leaves their kind out. | Send a PNG, JPEG, GIF, WebP, PDF or UTF-8 text, save text as UTF-8, or add the kind to `files.kinds`. |
| `files.name-mismatch`, `files.bad-name` | The name says another format, or breaks a name rule. | Rename the file as the message says, then send it again, or upload the file you meant. |
| `files.disk-full` | The state folder's disk filled up while the file was written. | Free some space on that disk, then send the file again. |
| `files.room-ended` | The room has ended, so it takes no new file. | Upload the file to an active room, or open a new one with `horkos rooms new`. |
| `files.room-full` | The room has no space left for the file. | Upload it to another room, or raise `files.room_quota_bytes` and restart the server. |
| `files.key-reused` | An `Idempotency-Key` was sent again with a different room, file or name. | Send a new key for each new upload. |
| `files.length-required` | The upload has no Content-Length, as with a chunked body. | Send the file's length in Content-Length. |
| `files.not-found` | No file has that id or number. | Use an id `horkos files` or `GET /api/rooms/{room}/files` lists. |
| `files.content-missing` | The file is recorded, but its bytes aren't in `files/sha256/`. | Restore the state folder from a backup; `horkos files check` lists every missing file. |
| `files.bad-history` | The server won't start: the ledger's file events can't have happened. | Run `horkos ledger check`, and report the event's seq: Horkos never guesses which files a room holds. |

The four attachment codes, such as `messages.file-elsewhere`, are in [Threads and messages](threads.md#problems-and-fixes). Every code has its own section in [Errors](errors.md#files).
