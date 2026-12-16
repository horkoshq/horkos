"""The files' error codes, files.*: every refusal FileRefused carries (horkos.files.errors),
each with the HTTP status the upload route answers with from P1.3-6c: too-large 413, empty 422,
format-refused 415, name-mismatch 422, bad-name 422, disk-full 507, room-ended 409, room-full 413
and key-reused 409; the routes' own, length-required 411, incomplete 400, not-found 404 and
content-missing 404; and files.bad-history, which stops the server's start.
"""

from horkos.errors.entry import REPORT, ErrorCode, entry

KEPT = (
    "PNG, JPEG, GIF and WebP images, PDFs and UTF-8 text, as files.kinds allows. Horkos never "
    "keeps anything a browser would run: HTML and SVG are kept only as plain text."
)

# fmt: off
FILE_ENTRIES: tuple[tuple[str, ErrorCode], ...] = (
    entry("files.too-large", "The file is larger than files.max_bytes", "The upload stopped at "
          "the first byte past files.max_bytes, so nothing of it was kept. The message gives the "
          "limit in MiB and bytes.", ("A large screenshot, video or archive.",
          "files.max_bytes was lowered."), ("send a smaller file, such as a cropped screenshot.",
          "raise files.max_bytes in horkos.yaml, then restart the server.")),
    entry("files.empty", "The file is empty", "The upload held no bytes, so there was nothing to "
          "keep.", ("The file on disk is empty.", "The upload was cut off before it began."),
          ("check the file holds something, then send it again.",)),
    entry("files.format-refused", "Horkos doesn't keep that format", "Horkos tells a file's "
          "format from its bytes, never from its name, and keeps " + KEPT + " The message says "
          "what the file looked like: a ZIP archive, a program, text that isn't UTF-8, text with "
          "a control character, or a kind files.kinds leaves out.", ("A ZIP, an Office "
          "document, a program or another format Horkos doesn't keep.", "Text saved in another "
          "encoding, such as Latin-1 or UTF-16.", "A kind left out of files.kinds."),
          ("send the file in a format Horkos keeps, such as a PNG screenshot or a PDF.",
           "save text as UTF-8.", "add the kind to files.kinds in horkos.yaml, then restart "
           "the server.")),
    entry("files.name-mismatch", "The file's name says another format", "An image's or a PDF's "
          "name must end as its format does: .png, .jpg or .jpeg, .gif, .webp or .pdf, in any "
          "case. A name that says one format and holds another can trick someone into opening "
          "the wrong thing. Text may have any ending.", ("The wrong file was picked.",
          "The file was renamed by hand."), ("rename the file to the ending the message gives.",
          "upload the file you meant.")),
    entry("files.bad-name", "The file's name can't be used", "A file's name is shown and used "
          "when it's downloaded, so it may hold no control character or bidirectional control, "
          "no / or \\, and must fit files.name_max_chars. It never names a file on disk.",
          ("A name sent with its folders.", "A name with a hidden control character.",
           "A very long name."), ("rename the file as the message says, then send it again.",)),
    entry("files.disk-full", "The state folder's disk is full", "The disk ran out of space "
          "while the file was written, so nothing of it was kept.", ("A full disk.",),
          ("free some space on the disk holding the state folder, then send the file again.",)),
    entry("files.room-ended", "The room has ended", "An ended room takes no new file. Its files "
          "stay, to read; a paused room still takes files.", ("The room was ended, by you or in "
          "another window, as the file was sent.",), ("an ended room stays for the record: "
          "upload the file to an active room, or open a new one with horkos rooms new.",)),
    entry("files.room-full", "The room has no space left for the file", "Each room holds at "
          "most files.room_quota_bytes, each distinct file counted once, so the same file "
          "uploaded again costs nothing. The message gives the room's usage, the quota and the "
          "file's size. Lowering the quota never removes a file.", ("Many large files in one "
          "room.", "files.room_quota_bytes was lowered."), ("upload the file to another room.",
          "raise files.room_quota_bytes in horkos.yaml, then restart the server.")),
    entry("files.key-reused", "The Idempotency-Key recorded another file", "A retried upload "
          "must send the same room, the same bytes and the same name as the first.",
          ("A client reused a key for a new upload.",), ("send a new key for each new upload.",)),
    entry("files.length-required", "The upload has no Content-Length", "An upload's size is "
          "checked against files.max_bytes and the room's quota before any byte is read, so it "
          "must say its length. A chunked body can't.", ("A client that streams the file "
          "without knowing its size.",), ("send the file's length in Content-Length.",)),
    entry("files.incomplete", "The upload ended early", "The body ended before as many bytes as "
          "its Content-Length said, so nothing was kept.", ("The connection dropped.",
          "The file changed or was cut off as it was sent."), ("send the whole file again.",)),
    entry("files.not-found", "There's no such file", "A file is named by its id with the "
          "current files.id_prefix, in any case, such as F-1042, or by its number alone. Anything "
          "else, or a number that isn't a file's, names no file.", ("A mistyped id.", "The id "
          "of a message or a room."), ("list a room's files with GET /api/rooms/{room}/files.",)),
    entry("files.content-missing", "The file's bytes are missing", "The ledger records the "
          "file, but files/sha256/ doesn't hold its bytes, so it can't be downloaded. The start "
          "logs files.missing once, with how many are missing.", ("The files folder was "
          "removed, or restored from an older copy.", "The disk lost the file."),
          ("restore the state folder from a backup.", "horkos files check lists every missing "
           "file.")),
    entry("files.bad-history", "The ledger's file history is impossible", "The file events in "
          "the ledger can't have happened, such as a file recorded for a room that doesn't "
          "exist, so the server won't start: Horkos never guesses which files a room holds.",
          ("A tool other than Horkos wrote to the ledger.", "A bug in Horkos."),
          ("run horkos ledger check.", f"report the event's seq with the bug report form, "
           f"{REPORT}."), "bug"),
)
# fmt: on
