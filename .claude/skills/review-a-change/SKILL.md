---
name: review-a-change
description: Check a finished change against this repository's hard rules, one by one, each with the command or the read that proves it. Use before you commit any change, and when you review someone else's pull request.
---

# Review a change

A checklist in a fixed order. Each item names where its rule lives and how to prove it holds;
the rules themselves stay in AGENTS.md and CONTRIBUTING.md, and aren't repeated here.

## Read first

- [The hard rules in AGENTS.md](../../../AGENTS.md#hard-rules), the list this follows.
- [Definition of done](../../../CONTRIBUTING.md#definition-of-done) and
  [Reviews and merging](../../../CONTRIBUTING.md#reviews-and-merging).
- The unit's spec: its scope limits and its list of tests.

## Steps

1. **Lines.** `just check-lines`, for the 500-line rule.
2. **Modules.** Look at the length of each module you added or grew: AGENTS.md leaves the
   150-line guide to review. Split a long one by job, as `server/src/horkos/files/` is split
   into decide, evolve, service and start.
3. **Generated files.** `just check-generated`: each file in `.horkos/generated.txt` is what its
   command writes. The update-generated-files skill says which to rerun.
4. **Pins and dependencies.** Read the diff of `server/pyproject.toml`, `web/package.json` and
   `desktop/src-tauri/Cargo.toml`: a new dependency has its reason in the pull request, and
   `just security` passes. No tool gets a second pin: the verify-tool-docs skill lists each one.
5. **Every platform.** Paths through `pathlib`, text read and written as UTF-8, no symlinks, and
   recipes as [Development setup](../../../CONTRIBUTING.md#development-setup) asks. CI runs
   Linux, macOS and Windows; the write-tests skill lists what has broken on Windows before.
6. **Design files.** `just check-hashes`: nothing in `design/` changed by hand, as
   [Design files](../../../CONTRIBUTING.md#design-files) says.
7. **First lines.** `just code-map` refuses, by name, a source file that doesn't say what it is.
8. **Scope.** Set `git diff --stat main` beside the spec: nothing it leaves to a later unit, and
   nothing outside it.
9. **Tests.** The tests the spec lists, each once, one danger each, as #54's body counts them,
   and nothing tested twice. See the write-tests skill.
10. **Docs.** Every page the change affects changes in the same pull request.
11. **Words.** `just check-terms`, and no tool named in the commit, the title or the body, as
    [AI-assisted contributions](../../../CONTRIBUTING.md#ai-assisted-contributions) says.
12. **The rest.** `just check` and `just hooks-run`.

## Done when

- `just check`, `just hooks-run`, `just check-generated` and `just security` pass after the last
  commit.
- Each item above holds, or the pull request says why it doesn't.

## Mistakes seen before

- A docstring promised more than the code did: `durable.private_folder` said every missing
  folder above was owner-only, and only the last was (#51). Read a changed docstring against its
  code.
- A move to avoid an import cycle is a layering choice, and says so: #53 moved `ServeError` into
  `server/src/horkos/server/books.py`, and #46 put the branch name rules in
  `server/src/horkos/config/refnames.py`, each with the reason in its body.
- A gap found outside the unit is reported, not fixed in place: #50 left `private_folder`'s gap
  for backups as it was, and #51 fixed it on its own.
