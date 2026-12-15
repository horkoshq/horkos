"""The file store's error codes, files.*: every refusal FileRefused carries (horkos.files.errors),
each with the HTTP status the upload route answers with from P1.3-6c: too-large 413, empty 422,
format-refused 415, name-mismatch 422, bad-name 422, disk-full 507.
"""

from horkos.errors.entry import ErrorCode, entry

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
)
# fmt: on
