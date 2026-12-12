-- Index events by stream and type, and show the trace in events_readable
-- A fake migration for the tests: it adds an index, and drops and re-creates a view and a
-- trigger.

CREATE INDEX events_by_stream_type ON events (stream, type);

DROP VIEW events_readable;
CREATE VIEW events_readable AS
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

DROP TRIGGER events_refuse_update;
CREATE TRIGGER events_refuse_update
BEFORE UPDATE ON events
BEGIN
    SELECT RAISE(ABORT, 'the ledger is append-only, always');
END;
