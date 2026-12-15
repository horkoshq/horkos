"""The threads section: the title every room's main thread shows, how long titles, ids and reasons
may be, how many threads can be open in a room, which tags a thread may carry, and which changes
need a reason.

Every field has a default, so the section is optional. horkos.threads reads it; see
docs/reference/threads.md. The one rule across fields, that main_title is a title threads accept
and fits title_max_chars, uses the text rules of horkos.text_rules, the same ones every thread
title is held to.
"""

from typing import Self

from pydantic import Field, model_validator
from pydantic_core import PydanticCustomError

from horkos.config.base import ConfigModel
from horkos.config.sections.thread_fields import IdChars, MaxOpen, MaxTags, ReasonRequired, Tags
from horkos.config.types import ReasonChars, TitleChars
from horkos.text_rules import code_point, nfc, refused_character


class ThreadsSection(ConfigModel):
    """How threads are named and limited: a thread is a conversation inside one room. Every room
    has the thread main; you open others for one topic each, and complete them when it's done."""

    main_title: str = Field(default="Main", min_length=1, examples=["Main", "Room"])
    """The title every room's main thread shows. main is a rule, not a record, so changing this
    retitles main in every room at once. It follows the title rules and must fit
    title_max_chars."""

    title_max_chars: TitleChars = Field(default=80, examples=[80])
    """The longest thread title, in characters, from 10 to 200."""

    id_max_chars: IdChars = Field(default=40, examples=[40])
    """The longest thread id, in characters, from 8 to 64. An id made from a title is cut at a
    hyphen to fit. Lowering it never renames a thread: ids already given stay as they are."""

    max_open: MaxOpen = Field(default=50, examples=[20])
    """How many threads can be open in one room, main included, at least 1: 1 means main only.
    Opening or reopening a thread beyond it is refused, naming the open threads. Lowering it never
    completes a thread."""

    tags: Tags = Field(default=(), examples=[["frontend", "backend", "release"]])
    """The tags a thread may carry: your team's vocabulary, each tag listed once. Empty allows any
    tag. A tag outside the list is refused when it's added; taking a tag off the list never
    untags a thread."""

    max_tags: MaxTags = Field(default=8, examples=[4])
    """How many tags one thread may carry, from 0 to 32. 0 turns tags off."""

    reason_max_chars: ReasonChars = Field(default=500, examples=[500])
    """The longest reason for completing or reopening a thread, in characters, from 20 to 2000."""

    reason_required: ReasonRequired = Field(default=(), examples=[["complete"]])
    """The changes that must give a reason: any of complete and reopen, each listed once. A
    reason is always allowed, and always recorded when given."""

    @model_validator(mode="after")
    def _main_title_fits(self) -> Self:
        """main_title must be a title threads accept: no control character, and no longer than
        title_max_chars once its whitespace is collapsed."""
        title = nfc(self.main_title)
        if (char := refused_character(title)) is not None:
            raise PydanticCustomError(
                "thread_main_title_character",
                "main_title holds {char}, a control character no thread title may hold. Remove it.",
                {"char": code_point(char), "key_path": "threads.main_title"},
            )
        length = len(" ".join(title.split()))
        if length > self.title_max_chars:
            raise PydanticCustomError(
                "thread_main_title_too_long",
                "main_title has {length} characters, but title_max_chars is {max}. Shorten "
                "main_title, or raise title_max_chars.",
                {"length": length, "max": self.title_max_chars,
                 "key_path": "threads.main_title"},
            )  # fmt: skip
        return self
