-- Add a trace to each event, and the traces table
-- A fake migration for the tests: it adds a column and a table.

ALTER TABLE events ADD COLUMN trace TEXT CHECK (trace IS NULL OR trace <> '');

CREATE TABLE traces (
    id TEXT PRIMARY KEY,
    started INTEGER NOT NULL CHECK (started >= 0)
) STRICT;
