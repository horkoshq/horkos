"""The conformance cases for the files section: each key's valid values and each rule broken,
the two the schema can't say included.

CASES in cases.py takes these in place, so the corpus stays one list."""

from tests.config.schema.case_kit import Case, bad, ok, setting

QUOTA = "quota-holds-a-file"
PREFIXES = "file-prefix-unique"


def files(name: str, key: str, value: object, valid: bool = True) -> Case:
    keys = f"files.{key}"
    return (ok if valid else bad)(f"files {name}", keys, setting(keys, value))


FILES_CASES: list[Case] = [
    ok("files empty", "files", setting("files", {})),
    bad("files a list", "files", setting("files", ["text"])),
    bad("unknown files key", "files", setting("files.quota", 10)),
    files("max_bytes 1024", "max_bytes", 1024),
    files("max_bytes 1 GiB", "max_bytes", 1_073_741_824),
    files("max_bytes 1023", "max_bytes", 1023, valid=False),
    files("max_bytes past 1 GiB", "max_bytes", 1_073_741_825, valid=False),
    files("max_bytes text", "max_bytes", "1024", valid=False),
    files("kinds one", "kinds", ["text"]),
    files("kinds all", "kinds", ["image", "pdf", "text"]),
    files("kinds none", "kinds", [], valid=False),
    files("kinds twice", "kinds", ["pdf", "pdf"], valid=False),
    files("kinds html", "kinds", ["html"], valid=False),
    files("kinds a word", "kinds", "text", valid=False),
    files("name_max_chars 16", "name_max_chars", 16),
    files("name_max_chars 255", "name_max_chars", 255),
    files("name_max_chars 15", "name_max_chars", 15, valid=False),
    files("name_max_chars 256", "name_max_chars", 256, valid=False),
    ok(
        "files room_quota_bytes 1 MiB",
        "files.room_quota_bytes files.max_bytes",
        setting("files.room_quota_bytes", 1_048_576, setting("files.max_bytes", 1024)),
    ),
    files("room_quota_bytes 1 TiB", "room_quota_bytes", 1_099_511_627_776),
    files("room_quota_bytes below 1 MiB", "room_quota_bytes", 1_048_575, valid=False),
    files("room_quota_bytes past 1 TiB", "room_quota_bytes", 1_099_511_627_777, valid=False),
    files("room_quota_bytes text", "room_quota_bytes", "1048576", valid=False),
    files("room_quota_bytes the largest file", "room_quota_bytes", 26_214_400),
    bad(
        "files room_quota_bytes below max_bytes",
        "files.room_quota_bytes files.max_bytes",
        setting("files.room_quota_bytes", 1_048_576, setting("files.max_bytes", 1_048_577)),
        cant_express=QUOTA,
    ),
    files("id_prefix F", "id_prefix", "F"),
    files("id_prefix of 6", "id_prefix", "FILE12"),
    files("id_prefix of 7", "id_prefix", "FILESXX", valid=False),
    files("id_prefix lowercase", "id_prefix", "f", valid=False),
    files("id_prefix starts with a digit", "id_prefix", "1F", valid=False),
    bad(
        "files id_prefix the rooms' own",
        "files.id_prefix rooms.id_prefix",
        setting("files.id_prefix", "R"),
        cant_express=PREFIXES,
    ),
    bad(
        "files id_prefix the messages' own",
        "files.id_prefix messages.id_prefix",
        setting("files.id_prefix", "M"),
        cant_express=PREFIXES,
    ),
]
"""files: each key's valid values and each rule broken."""
