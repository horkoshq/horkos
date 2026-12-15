---
name: add-a-config-key
description: Add a key or a section to horkos.yaml, with its model, rules, tests, schema and reference. Use when a change needs a new setting, a new limit or a new section, or changes a key's type, default or bounds.
---

# Add a config key

`horkos.yaml` is checked against models, and the schema, the reference and the environment
variable names are written from them: a key starts in its model, and the rest follows.

## Read first

- [Adding a config section](../../../CONTRIBUTING.md#adding-a-config-section), and for a rename,
  a move or a changed meaning,
  [Changing the config format](../../../CONTRIBUTING.md#changing-the-config-format).
- [The config package in the code map](../../../docs/contributing/code-map/config.md).
- A section to copy: `server/src/horkos/config/sections/files.py`, and its tests,
  `server/tests/config/test_files.py`.

## Steps

1. **The field**, with the feature that reads it, in its section's file in
   `server/src/horkos/config/sections/`: a strict type, its bounds, a default and a docstring
   under it written for the user. A rule checked in code gets its schema form beside it.
2. **A new section** is a field of `HorkosConfig` in `server/src/horkos/config/root.py`,
   re-exported in `server/src/horkos/config/__init__.py`. A new key updates its section's field
   docstring there, which sums the section up.
3. **A rule between two keys** goes in the section's own `model_validator`, as the quota rule in
   `server/src/horkos/config/sections/files.py` does; one across sections goes in
   `HorkosConfig`'s validator in `server/src/horkos/config/root.py`, with its `key_path`. Either
   gets a line in `CANT_EXPRESS` in `server/src/horkos/config/schema/build.py`.
4. **The example**: add the key to `full_example()` in
   `server/src/horkos/config/schema/example.py`, and to `minimal()` in
   `server/tests/config/examples.py` if it's required.
5. **Its tests**, in the section's `server/tests/config/test_files.py` or its like: valid values,
   each rule broken once, each message's exact text.
6. **Conformance cases**, a valid and an invalid value per rule, in the section's file beside
   `server/tests/config/schema/cases.py`, such as `server/tests/config/schema/cases_files.py`.
7. **The tests that list every key** take the new one:
   `server/tests/config/loader/test_keys.py` (both lists),
   `server/tests/config/loader/test_load.py`, `server/tests/config/schema/test_fields.py`, the
   counts in `server/tests/config/commands/test_explain.py`, and for a new `CANT_EXPRESS` line
   `server/tests/config/schema/test_build.py`.
8. **Regenerate** with `just config-docs`: `docs/schema/horkos.schema.json` and
   `docs/reference/configuration.md`, never by hand.
9. **The feature's reference page**: its section's example and table, such as "The rooms
   section" in `docs/reference/rooms.md`.
10. **An example** that sets the key, such as `examples/product-team/horkos.yaml`, changes its
    old copy in `server/tests/config/migrations/fixtures/` too, as #48 and #49 did.
11. **Pass it in.** The service gets the value as a setting at start, and `decide` takes it as
    an argument: it never reads the config itself.

## Done when

- `just server-test` passes, `server/tests/config/test_conventions.py` included.
- `just check-generated` passes for the schema and the reference.
- `HORKOS_SECTION__KEY` overrides it, as Adding a config section says.

## Mistakes seen before

- Every new key must be added to the existing tests that list all keys: #50 touched nine of them
  and #53 six, which each body counted against the size guide.
