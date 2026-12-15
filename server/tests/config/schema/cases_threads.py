"""The conformance cases for the threads and messages sections: each key's valid values and each
rule broken, the two the schema can't say included.

CASES in cases.py takes these in place, so the corpus stays one list."""

from tests.config.schema.case_kit import Case, bad, ok, setting

FITS = "main-title-fits"
PREFIXES = "message-prefix-not-room-prefix"


def thread(name: str, key: str, value: object, valid: bool = True, **extra: str) -> Case:
    keys = f"threads.{key}"
    return (ok if valid else bad)(f"threads {name}", keys, setting(keys, value), **extra)


def message(name: str, key: str, value: object, valid: bool = True, **extra: str) -> Case:
    keys = f"messages.{key}"
    return (ok if valid else bad)(f"messages {name}", keys, setting(keys, value), **extra)


THREADS_CASES: list[Case] = [
    ok("threads empty", "threads", setting("threads", {})),
    bad("threads a list", "threads", setting("threads", ["Main"])),
    bad("unknown threads key", "threads", setting("threads.max_threads", 3)),
    thread("main_title plain", "main_title", "Room talk"),
    thread("main_title empty", "main_title", "", valid=False),
    thread("main_title a number", "main_title", 7, valid=False),
    bad(
        "threads main_title too long for 10",
        "threads.main_title threads.title_max_chars",
        setting("threads.main_title", "The whole room", setting("threads.title_max_chars", 10)),
        cant_express=FITS,
    ),
    thread("title_max_chars 10", "title_max_chars", 10),
    thread("title_max_chars 200", "title_max_chars", 200),
    thread("title_max_chars 9", "title_max_chars", 9, valid=False),
    thread("title_max_chars 201", "title_max_chars", 201, valid=False),
    thread("id_max_chars 8", "id_max_chars", 8),
    thread("id_max_chars 64", "id_max_chars", 64),
    thread("id_max_chars 7", "id_max_chars", 7, valid=False),
    thread("id_max_chars 65", "id_max_chars", 65, valid=False),
    thread("max_open 1", "max_open", 1),
    thread("max_open 0", "max_open", 0, valid=False),
    thread("max_open text", "max_open", "5", valid=False),
    thread("tags none", "tags", []),
    thread("tags a vocabulary", "tags", ["frontend", "backend", "release-2"]),
    thread("tags of 24", "tags", ["x" * 24]),
    thread("tags of 25", "tags", ["x" * 25], valid=False),
    thread("tags uppercase", "tags", ["Backend"], valid=False),
    thread("tags with a space", "tags", ["back end"], valid=False),
    thread("tags double hyphen", "tags", ["back--end"], valid=False),
    thread("tags twice", "tags", ["backend", "backend"], valid=False),
    thread("tags a word", "tags", "backend", valid=False),
    thread("max_tags 0", "max_tags", 0),
    thread("max_tags 32", "max_tags", 32),
    thread("max_tags 33", "max_tags", 33, valid=False),
    thread("max_tags -1", "max_tags", -1, valid=False),
    thread("reason_max_chars 20", "reason_max_chars", 20),
    thread("reason_max_chars 2000", "reason_max_chars", 2000),
    thread("reason_max_chars 19", "reason_max_chars", 19, valid=False),
    thread("reason_max_chars 2001", "reason_max_chars", 2001, valid=False),
    thread("reason_required none", "reason_required", []),
    thread("reason_required both", "reason_required", ["complete", "reopen"]),
    thread("reason_required twice", "reason_required", ["complete", "complete"], valid=False),
    thread("reason_required rename", "reason_required", ["rename"], valid=False),
    ok("messages empty", "messages", setting("messages", {})),
    bad("messages a list", "messages", setting("messages", ["M"])),
    bad("unknown messages key", "messages", setting("messages.prefix", "M")),
    message("id_prefix M", "id_prefix", "M"),
    message("id_prefix of 6", "id_prefix", "MSG123"),
    message("id_prefix of 7", "id_prefix", "MESSAGE", valid=False),
    message("id_prefix lowercase", "id_prefix", "m", valid=False),
    message("id_prefix starts with a digit", "id_prefix", "1M", valid=False),
    message("id_prefix the rooms' R", "id_prefix", "R", valid=False, cant_express=PREFIXES),
    bad(
        "messages id_prefix the rooms' own",
        "messages.id_prefix rooms.id_prefix",
        setting("messages.id_prefix", "ROOM", setting("rooms.id_prefix", "ROOM")),
        cant_express=PREFIXES,
    ),
    ok(
        "messages id_prefix R once rooms use another",
        "messages.id_prefix",
        setting("messages.id_prefix", "R", setting("rooms.id_prefix", "ROOM")),
    ),
    message("max_chars 100", "max_chars", 100),
    message("max_chars 200000", "max_chars", 200_000),
    message("max_chars 99", "max_chars", 99, valid=False),
    message("max_chars 200001", "max_chars", 200_001, valid=False),
    message("max_chars true", "max_chars", True, valid=False),
    message("max_files 0", "max_files", 0),
    message("max_files 50", "max_files", 50),
    message("max_files 51", "max_files", 51, valid=False),
    message("max_files as text", "max_files", "10", valid=False),
]
"""threads and messages: each key's valid values and each rule broken, the ones across keys and
sections included: main_title fits title_max_chars, and messages don't take the rooms' prefix."""
