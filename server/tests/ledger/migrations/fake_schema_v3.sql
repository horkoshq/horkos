-- A fake schema.sql at version 3, for the tests: schema.sql as a contributor would write it
-- after the two migrations in fake_sql/.
--
-- The ledger's schema: every table, trigger, index and view, in one file.
--
-- The ledger records what happened in a room: every ask, queue move, verdict, GO, hold and
-- config change, in order, and who did it. Events are only ever appended. The triggers below
-- refuse every change to a stored event, from Horkos or from any other tool, so this file is the
-- whole contract. See docs/adr/0005-sqlite-event-store.md and docs/reference/ledger.md.
--
-- Horkos applies this file when it creates a ledger, in one transaction. Every statement says
-- IF NOT EXISTS, so applying it again changes nothing. Needs SQLite 3.38.0 or later: STRICT
-- tables came in 3.37.0 and the JSON functions were built in from 3.38.0.
-- Sources: https://www.sqlite.org/stricttables.html, https://www.sqlite.org/json1.html

-- events: one row per event, never changed once written.
-- seq is the rowid. Without AUTOINCREMENT, SQLite gives a new row the largest rowid plus one,
-- and can reuse a rowid only after rows are deleted. Deletes are refused below, so a seq is never
-- reused. Source: https://www.sqlite.org/autoinc.html
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY CHECK (seq >= 1),        -- 1, 2, 3...: the order events were recorded
    time INTEGER NOT NULL CHECK (time >= 0),         -- microseconds since 1970-01-01, UTC
    stream TEXT NOT NULL CHECK (stream <> ''),       -- what it is about: room:R-1, unit:U-141
    type TEXT NOT NULL CHECK (type <> ''),           -- what happened: ask.created
    version INTEGER NOT NULL CHECK (version >= 1),   -- the version of this type's payload
    actor TEXT NOT NULL CHECK (actor <> ''),         -- who did it: a handle, an agent, or horkos
    payload TEXT NOT NULL CHECK (json_valid(payload)), -- the details, a JSON object
    key TEXT,                                        -- set by a writer so a retry never writes twice
    trace TEXT CHECK (trace IS NULL OR trace <> '')  -- the trace it belongs to, if any
) STRICT;

-- No event is ever changed or deleted, whatever tool tries.
CREATE TRIGGER IF NOT EXISTS events_refuse_update
BEFORE UPDATE ON events
BEGIN
    SELECT RAISE(ABORT, 'the ledger is append-only, always');
END;

CREATE TRIGGER IF NOT EXISTS events_refuse_delete
BEFORE DELETE ON events
BEGIN
    SELECT RAISE(ABORT, 'the ledger is append-only');
END;

-- A new event comes after every stored one: its seq is larger, and its time is no earlier.
-- So the order of seq is the order of time, and a time range is a seq range. This also refuses
-- INSERT OR REPLACE, which deletes the row it collides with and fires no delete trigger unless
-- recursive triggers are on in that connection. NEW.seq is -1 when SQLite picks it.
-- Sources: https://www.sqlite.org/lang_conflict.html, https://www.sqlite.org/lang_createtrigger.html
CREATE TRIGGER IF NOT EXISTS events_refuse_out_of_order
BEFORE INSERT ON events
WHEN (NEW.seq <> -1 AND NEW.seq <= (SELECT max(seq) FROM events))
    OR NEW.time < (SELECT max(time) FROM events)
    OR (NEW.key IS NOT NULL AND EXISTS (SELECT 1 FROM events WHERE key = NEW.key))
BEGIN
    SELECT RAISE(ABORT, 'the ledger is append-only');
END;

-- sequences: the last number given out for each name, such as ask for A-1, A-2...
-- The only table whose rows change: a number only ever goes up, and a name is never removed.
CREATE TABLE IF NOT EXISTS sequences (
    name TEXT PRIMARY KEY,
    last INTEGER NOT NULL CHECK (last >= 1)
) STRICT;

CREATE TRIGGER IF NOT EXISTS sequences_refuse_going_back
BEFORE UPDATE ON sequences
WHEN NEW.last < OLD.last OR NEW.name IS NOT OLD.name
BEGIN
    SELECT RAISE(ABORT, 'a sequence never goes back');
END;

CREATE TRIGGER IF NOT EXISTS sequences_refuse_delete
BEFORE DELETE ON sequences
BEGIN
    SELECT RAISE(ABORT, 'a sequence never goes back');
END;

CREATE TRIGGER IF NOT EXISTS sequences_refuse_replace
BEFORE INSERT ON sequences
WHEN EXISTS (SELECT 1 FROM sequences WHERE name = NEW.name)
BEGIN
    SELECT RAISE(ABORT, 'a sequence never goes back');
END;

-- Indexes: one for each filter the ledger's own queries use, and nothing else. An index entry
-- always holds the row's rowid, so an index on (stream) is ordered by (stream, seq): it finds a
-- stream's events newest first with no sort.
CREATE INDEX IF NOT EXISTS events_by_stream ON events (stream);  -- (stream, seq)
CREATE INDEX IF NOT EXISTS events_by_type ON events (type);      -- (type, seq)
CREATE INDEX IF NOT EXISTS events_by_actor ON events (actor);    -- (actor, seq)
CREATE INDEX IF NOT EXISTS events_by_time ON events (time);      -- (time, seq)
CREATE INDEX IF NOT EXISTS events_by_stream_type ON events (stream, type);

-- A key is used once. Most events have none, so only the events that do are indexed.
CREATE UNIQUE INDEX IF NOT EXISTS events_by_key ON events (key) WHERE key IS NOT NULL;

-- events_readable: the events, with the time as ISO 8601 in UTC to the microsecond. Open this
-- one in a database browser.
CREATE VIEW IF NOT EXISTS events_readable AS
SELECT
    seq,
    strftime('%Y-%m-%dT%H:%M:%S', time / 1000000, 'unixepoch')
        || printf('.%06dZ', time % 1000000) AS time,
    stream,
    type,
    version,
    actor,
    payload,
    key,
    trace
FROM events;

-- event_types: each type of event, how many there are, and when the first and the last of
-- them were recorded, in UTC. Counting reads only the type index.
CREATE VIEW IF NOT EXISTS event_types AS
SELECT
    counted.type,
    counted.count,
    strftime('%Y-%m-%dT%H:%M:%SZ', first_event.time / 1000000, 'unixepoch') AS first_time,
    strftime('%Y-%m-%dT%H:%M:%SZ', last_event.time / 1000000, 'unixepoch') AS last_time
FROM (
    SELECT type, count(*) AS count, min(seq) AS first_seq, max(seq) AS last_seq
    FROM events
    GROUP BY type
) AS counted
JOIN events AS first_event ON first_event.seq = counted.first_seq
JOIN events AS last_event ON last_event.seq = counted.last_seq;

-- traces: the traces events belong to.
CREATE TABLE IF NOT EXISTS traces (
    id TEXT PRIMARY KEY,
    started INTEGER NOT NULL CHECK (started >= 0)
) STRICT;

-- The schema's version. Horkos refuses to open a ledger with a newer one.
PRAGMA user_version = 3;
