"""The conformance cases for the rooms section: each key's valid values and each rule broken.

CASES in cases.py takes these in place, so the corpus stays one list."""

from tests.config.schema.case_kit import Case, bad, ok, setting

FITS = "default-title-fits"


def room(name: str, key: str, value: object, valid: bool = True, **extra: str) -> Case:
    keys = f"rooms.{key}"
    return (ok if valid else bad)(f"rooms {name}", keys, setting(keys, value), **extra)


def both(title: str, max_chars: int) -> Case:
    """default_title against title_max_chars: the rule across the two keys."""
    data = setting("rooms.default_title", title, setting("rooms.title_max_chars", max_chars))
    return bad(f"rooms default_title too long for {max_chars}",
               "rooms.default_title rooms.title_max_chars", data, cant_express=FITS)  # fmt: skip


ROOMS_CASES: list[Case] = [
    ok("rooms empty", "rooms", setting("rooms", {})),
    bad("rooms a list", "rooms", setting("rooms", ["R"])),
    bad("unknown rooms key", "rooms", setting("rooms.prefix", "R")),
    room("id_prefix R", "id_prefix", "R"),
    room("id_prefix of 6", "id_prefix", "ROOM42"),
    room("id_prefix of 7", "id_prefix", "ROOMS42", valid=False),
    room("id_prefix lowercase", "id_prefix", "r", valid=False),
    room("id_prefix starts with a digit", "id_prefix", "2R", valid=False),
    room("id_prefix with a hyphen", "id_prefix", "R-", valid=False),
    room("id_prefix empty", "id_prefix", "", valid=False),
    room("default_title plain", "default_title", "Work"),
    room("default_title both placeholders", "default_title", "Room {number} of {date}"),
    room("default_title unknown placeholder", "default_title", "Room {n}", valid=False),
    room("default_title stray brace", "default_title", "Room }", valid=False),
    room("default_title unclosed brace", "default_title", "Room {number", valid=False),
    room("default_title empty", "default_title", "", valid=False),
    room("default_title a number", "default_title", 7, valid=False),
    both("Room {number} " + "x" * 50, 60),
    room("title_max_chars 10", "title_max_chars", 10, valid=False, cant_express=FITS),
    ok(
        "rooms title_max_chars 10 with a short default",
        "rooms.title_max_chars",
        setting("rooms.default_title", "{date}", setting("rooms.title_max_chars", 10)),
    ),
    room("title_max_chars 200", "title_max_chars", 200),
    room("title_max_chars 9", "title_max_chars", 9, valid=False),
    room("title_max_chars 201", "title_max_chars", 201, valid=False),
    room("title_max_chars text", "title_max_chars", "80", valid=False),
    room("reason_max_chars 20", "reason_max_chars", 20),
    room("reason_max_chars 2000", "reason_max_chars", 2000),
    room("reason_max_chars 19", "reason_max_chars", 19, valid=False),
    room("reason_max_chars 2001", "reason_max_chars", 2001, valid=False),
    room("max_active 1", "max_active", 1),
    room("max_active 12", "max_active", 12),
    room("max_active 0", "max_active", 0, valid=False),
    room("max_active true", "max_active", True, valid=False),
    room("start_with_one false", "start_with_one", False),
    room("start_with_one a word", "start_with_one", "no", valid=False),
    room("reason_required none", "reason_required", []),
    room("reason_required all", "reason_required", ["pause", "resume", "end"]),
    room("reason_required twice", "reason_required", ["end", "end"], valid=False),
    room("reason_required rename", "reason_required", ["rename"], valid=False),
    room("reason_required a word", "reason_required", "end", valid=False),
]
"""rooms: each key's valid values and each rule broken, the one across keys included: the
default title, with the longest number, fits title_max_chars."""
