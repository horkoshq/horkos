# Ledger migrations

Each file here takes a ledger from one schema version to the next. Version 1 is what `schema.sql` made, so the first file is `0002_<name>.sql`. There are none yet.

## Add one

1. Name it `NNNN_short_name.sql`, where `NNNN` is the version it produces: `0002_add_tags.sql`. Lowercase letters, digits and underscores.
2. Start it with a one-line comment that says what it does, with no full stop: `-- Add the tags table`. `horkos ledger migrate` shows it before migrating.
3. Change `schema.sql` to match, so a new ledger is made in one step, and bump `SCHEMA_VERSION` in `layout.py` to `NNNN`.
4. Run the ledger tests. `test_schema_equivalence.py` makes one ledger from `schema.sql` and one from version 1 plus every file here, and fails unless their tables, triggers, indexes and views match.

The runner checks the files are numbered 2, 3, 4 and on, with no gap and no repeat, up to `SCHEMA_VERSION`. It runs each in a transaction of its own, after a checked backup, and stamps `PRAGMA user_version` in the same transaction. A step that fails is rolled back, and the ledger stays at the version before it.

## The rules

A migration may:

- add tables, columns, indexes and views;
- drop and re-create triggers and views.

A migration never:

- changes or deletes an event row. The triggers refuse it anyway. A change in what an event means is an upcaster, in `horkos/ledger/upcasters.py`;
- drops, renames or rebuilds the `events` table. On `events`, only `ALTER TABLE events ADD COLUMN` is allowed, with a type, since it's STRICT, and a constant default or none. A change that needs SQLite's 12-step rebuild of `events` needs an ADR first;
- runs `BEGIN`, `COMMIT`, `ROLLBACK`, `SAVEPOINT`, `VACUUM`, `ATTACH` or any `PRAGMA`: the runner owns the transaction and the version.

The registry refuses a file with a statement that breaks these, and a test runs every file here against a version 1 ledger full of events and checks every event row is byte-identical afterwards.
