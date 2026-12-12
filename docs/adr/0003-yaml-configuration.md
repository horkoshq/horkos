---
title: "ADR-0003: YAML for product configuration"
description: "horkos.yaml and the role files are YAML, validated by a JSON Schema. Repository tooling config stays TOML."
status: Accepted
date: 2026-12-12
decided: 2026-12-11
---

# ADR-0003: YAML for product configuration

**Status:** Accepted. **Date:** 12 Dec 2026. **Decided:** 11 Dec 2026.

!!! note "Not built yet"
    The configuration loader, its schema and the editors that write it are built in P0.7: the schema and its reference in P0.7-3, errors that name the file and line in P0.7-2, and edits that keep comments in P0.7-6. Until then, Horkos reads no `horkos.yaml`.

## Context and problem

A project will configure Horkos in `horkos.yaml`, at the root of its repository, and in role files that describe each agent. The config holds nested sections, such as engines, review rules and operators, and the role files hold long prompt text.

People edit it by hand, so editors should complete and check it as they type, from a JSON Schema. Later, the CLI, the API and the settings screen in the UI will edit the same files, and the UI will show every change as a YAML diff before saving. The question is which format the product config uses.

This is about the product's config, which users write. The repository's own tooling config, `.horkos/*.toml`, is a separate matter, settled below.

## Decision drivers

- Comments, so a team can say why a rule is there.
- Nesting that stays readable at four or five levels.
- Long, multi-line text, for role prompts, without escaping.
- Completion and validation in common editors, from one schema.
- Programs can edit a file without losing the comments people wrote.

## Options considered

### YAML

- Good: comments, readable nesting and block strings (`|`) for multi-line role text.
- Good: editors with a YAML language server complete and check it from a JSON Schema.
- Bad: implicit typing. `no` and `on` are booleans in YAML 1.1, and `3.10` is a number in every version, not a string.
- Bad: a parse error can be hard to place without a careful loader.

### TOML

- Good: comments, explicit types, and a parser in Python's standard library.
- Bad: deep nesting becomes long `[a.b.c]` headers or arrays of tables, which are hard to read for review rules and agents.
- Bad: Python's standard library reads TOML but cannot write it, so round-trip edits need a library either way.

### JSON

- Good: one exact grammar, a parser everywhere, and JSON Schema is native.
- Bad: no comments, and multi-line prompts become escaped strings.

### Python files

- Good: full power: loops, imports, computed values.
- Bad: config that runs code. The CLI, the API and the UI could not edit it safely, and loading a project's config would execute it.

## Decision

Chosen: YAML for `horkos.yaml` and the role files, validated against a JSON Schema, because it has comments, readable nesting and block strings, and editors support it through the schema.

The loader closes YAML's pitfalls:

- It follows YAML 1.2's core schema, where only forms of `true` and `false` are booleans, and builds only plain data: mappings, lists, strings, numbers, booleans and null. It constructs no objects from tags.
- Every value is then validated against the schema. A value that parsed to the wrong type, such as `version: 3.10` read as a number, is an error that says to quote it, not a silent change.
- Duplicate keys are an error, not a silent overwrite.

The schema and its reference are written in P0.7-3, and no YAML library is chosen in this ADR: the units that build the loader choose it against these rules.

Repository tooling config in `.horkos/*.toml` stays TOML. Python's standard library reads it, with `tomllib`, so the checks need no dependency, and contributors edit it, not users. Its nesting is shallow.

## Consequences

- Good: config files carry comments, and role prompts are plain text in block strings.
- Good: editors complete and check `horkos.yaml` from the schema.
- Bad: implicit typing is a trap for anyone who writes YAML. The loader's rules and the schema turn it into an error with a fix, instead of a wrong value.
- Bad: errors must name the file and line, or YAML is hard to debug. That is built in P0.7-2.
- Bad: programs that edit the config must keep comments and layout. Round-trip edits are built in P0.7-6, and need a library that keeps comments.
- Bad: two config formats in one repository, YAML for users and TOML for repository tooling. The rule is simple: what users write is YAML.
- Watch: errors that reach users as a wrong value instead of a schema error. Each one is a loader bug.

## Links

- [YAML 1.2.2](https://yaml.org/spec/1.2.2/), the core schema, checked 12 Dec 2026.
- [JSON Schema](https://json-schema.org/), checked 12 Dec 2026.
- [`tomllib`](https://docs.python.org/3/library/tomllib.html), which reads TOML and does not write it, checked 12 Dec 2026.
- [Voice and content](../design/voice-and-content.md): the settings save copy and the config errors.
