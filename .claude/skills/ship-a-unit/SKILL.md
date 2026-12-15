---
name: ship-a-unit
description: Build a unit from its spec through to an open pull request, in a fixed order. Use when you start a unit such as P1.3-6d, or any change that ends in a pull request, and need the steps from reading the spec to watching the checks.
---

# Ship a unit

A unit is one piece of the roadmap, built from its spec and landed as one squash-merged pull
request. The same steps in the same order keep it inside its scope and its size.

## Read first

- The unit's spec, whole, before any code: its rules, scope limits, tests and Report section.
- [AGENTS.md](../../../AGENTS.md), then the one package page you need from
  [the code map](../../../docs/contributing/code-map/index.md).
- [Branches](../../../CONTRIBUTING.md#branches), [Commits](../../../CONTRIBUTING.md#commits),
  [Sign your commits](../../../CONTRIBUTING.md#sign-your-commits-dco),
  [Pull requests](../../../CONTRIBUTING.md#pull-requests),
  [Definition of done](../../../CONTRIBUTING.md#definition-of-done) and
  [AI-assisted contributions](../../../CONTRIBUTING.md#ai-assisted-contributions).

## Steps

1. Start from an up-to-date `main`: `git switch main`, `git pull --ff-only`, then
   `git switch -c type/short-description`, named as Branches says.
2. Check every source the spec relies on: the verify-tool-docs skill.
3. Build in the order the spec gives, with the skill for each part: change-the-ledger,
   write-a-book, add-a-config-key, add-an-error-code, add-a-log-event, add-an-api-route,
   add-a-cli-command, write-tests and write-docs.
4. Count as you go with `git diff --stat main`: files and added lines, generated files left out
   and tests counted apart. Past the size the spec sets, stop and report.
5. Regenerate what's generated: the update-generated-files skill.
6. Do every step of the spec's "Prove it locally", and keep the output for the report.
7. Go through the review-a-change skill.
8. Check the title first, `uv --directory server run --locked horkos check commit-title "..."`,
   then commit once, signed and signed off: `git commit -S -s -m "..."`.
9. Read `git log -1 --format=%B` against AI-assisted contributions: `Signed-off-by` is the only
   trailer. Pipe it to `uv --directory server run --locked horkos check terms --stdin`.
10. After that last commit, run `just check`, `just hooks-run`, `just check-generated` and
    `just security` again.
11. Push the branch, and open the pull request with `gh pr create`, its title the commit's. The
    body says what it adds, how it was proved and the scope limits, as #53's and #54's do.
12. Check the title and body the same way: pipe
    `gh pr view --json title,body --jq '.title + "\n" + .body'` to the terms check.
13. Watch with `gh pr checks --watch` until every check passes. Never merge: the operator does.
14. Report what the spec's Report section lists.

## Done when

- `gh pr checks` shows every check passed, CI passed among them.
- The report is written, with the local checks run after the last commit.
- The pull request is open, and not merged.

## Mistakes seen before

- A unit that passed locally failed at its first CI run on Windows: one real bug, and tests that
  assumed POSIX (#43). Local checks aren't the end: watch every platform.
- Code scanning flagged #41's first push. It was fixed in a second commit, not dismissed, and the
  pull request squashed to one.
- #50 and #53 came in over the size guide. Each said so in its body, under "Size" and "Over the
  size rule", with why, instead of leaving review to find it.
