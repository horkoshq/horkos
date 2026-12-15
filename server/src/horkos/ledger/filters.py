"""EventFilter, and the SQL that finds the seqs of the events a filter matches.

Every piece of SQL here is a constant. A filter picks which pieces to join, never what they say,
and every value goes in as a parameter. Each filter column has its own index, and an index entry
holds the row's seq, so finding a page of seqs reads only the index: EXPLAIN QUERY PLAN shows
SEARCH ... USING COVERING INDEX. See tests/ledger/test_plans.py.

A filter on a stream alone reads events_by_stream alone: the index is ordered by (stream, seq),
so a stream's page, newest or oldest first, is a range of it with no sort, however long the
ledger. Books keep one stream per thing for this, such as a thread's messages
(messages:R-2/checkout-api), so reading one never touches another's events.
"""

import re
from dataclasses import dataclass

from horkos.ledger.errors import LedgerError
from horkos.ledger.events import TYPE_PATTERN, StoredEvent, check_name

TYPE_PREFIX = re.compile(r"(?:[a-z][a-z0-9_]*\.)+")
LAST_SEQ = 2**63 - 1
"""The largest seq SQLite can store: the upper bound when none is given."""

STREAM_IS = "stream = ?"  # events_by_stream
TYPE_IS = "type = ?"  # events_by_type
TYPE_STARTS = "type >= ? AND type < ?"  # events_by_type, a range of types
ACTOR_IS = "actor = ?"  # events_by_actor
SEQ_BETWEEN = "seq > ? AND seq < ?"  # the rowid: every query has both bounds
# A type prefix is a range of the type index, as wide as the seq range, so SQLite would rather
# read the table in seq order. INDEXED BY keeps it on the index when nothing narrower is given.
# Source: https://www.sqlite.org/lang_indexedby.html
FROM_EVENTS = "SELECT seq FROM events WHERE"
FROM_TYPE_INDEX = "SELECT seq FROM events INDEXED BY events_by_type WHERE"
NEWEST_FIRST = "ORDER BY seq DESC LIMIT ?"
OLDEST_FIRST = "ORDER BY seq LIMIT ?"


@dataclass(frozen=True, slots=True)
class EventFilter:
    """Which events to read. Every field left as None matches every event.

    `type` is a type, such as ask.created, or a prefix ending in a dot, such as ask. for every
    ask event. `since` and `until` are microseconds since the epoch: since includes its moment,
    until doesn't. `after_seq` and `before_seq` are exclusive bounds on seq.
    """

    stream: str | None = None
    type: str | None = None
    actor: str | None = None
    since: int | None = None
    until: int | None = None
    after_seq: int | None = None
    before_seq: int | None = None

    def __post_init__(self) -> None:
        for what, value in (("stream", self.stream), ("actor", self.actor)):
            if value is not None:
                check_name(what, value)
        if self.type is not None and not (
            TYPE_PATTERN.fullmatch(self.type) or TYPE_PREFIX.fullmatch(self.type)
        ):
            raise LedgerError(
                f"The type {self.type!r} isn't a type or a prefix of one.",
                "give a type such as ask.created, or a prefix ending in a dot, such as ask.",
                code="ledger.bad-filter",
            )

    def matches(self, event: StoredEvent) -> bool:
        """Whether `event` is one this filter picks: what keys_sql asks SQLite, in Python, for
        events read one at a time from a damaged ledger."""
        type_ = self.type
        prefix = type_ is not None and type_.endswith(".")
        return (
            self.stream in (None, event.stream)
            and self.actor in (None, event.actor)
            and (type_ is None or event.type == type_ or (prefix and event.type.startswith(type_)))
            and (self.since is None or event.time >= self.since)
            and (self.until is None or event.time < self.until)
            and (self.after_seq is None or event.seq > self.after_seq)
            and (self.before_seq is None or event.seq < self.before_seq)
        )


def keys_sql(
    where: EventFilter, after: int, before: int, newest_first: bool
) -> tuple[str, list[object]]:
    """The query for the seqs `where` matches between seq `after` and `before`, exclusive, with
    its parameters, before LIMIT's. The reader works out the seq bounds, since and until
    included."""
    terms: list[str] = []
    parameters: list[object] = []
    if where.stream is not None:
        terms.append(STREAM_IS)
        parameters.append(where.stream)
    if where.type is not None and where.type.endswith("."):
        # Every type that starts with the prefix sorts from it up to the prefix with its last
        # character, the dot, raised by one: ask. to ask/.
        terms.append(TYPE_STARTS)
        parameters += [where.type, where.type[:-1] + chr(ord(".") + 1)]
    elif where.type is not None:
        terms.append(TYPE_IS)
        parameters.append(where.type)
    if where.actor is not None:
        terms.append(ACTOR_IS)
        parameters.append(where.actor)
    terms.append(SEQ_BETWEEN)
    parameters += [after, before]
    order = NEWEST_FIRST if newest_first else OLDEST_FIRST
    prefix_only = TYPE_STARTS in terms and where.stream is None and where.actor is None
    select = FROM_TYPE_INDEX if prefix_only else FROM_EVENTS
    return " ".join((select, " AND ".join(terms), order)), parameters
