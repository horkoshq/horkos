# DiffViewer

A unified diff with line numbers, a sign column and word-level emphasis, readable without colour.

## When to use

Unit diffs, review findings in context, config changes larger than the YAML preview.

## Anatomy and sizes

Header (file path, +/− counts, wrap toggle) · hunk rows (`diff-hunk-bg`) · line rows: old number, new number, sign (+ or −), code in `code` style. Added rows `diff-add-bg`, removed `diff-del-bg`, changed words `diff-*-emph` (removed words also struck through).

## Variants

Unified only in 1.0 (inferred: split view needs width the inspector layout does not have at 1280 px).

## States

Wrap off by default; wrap on breaks long lines. Hover highlights nothing: diffs never animate.

## Keyboard

The table is in tab order through its controls; arrow keys scroll when focused.

## Accessibility

Signs are visible text in their own column; screen readers hear 'Added:' and 'Removed:' before each changed line. Text stays `text-primary` on every row background (checked in the contrast table).

## Content

Paths relative to the repo root. Counts as `+6 −2` with a real minus sign.

## Do

- Keep line numbers; reviewers cite them.

## Don't

- Don't colour the code text itself red or green.

## What the consumer provides

`file` · `hunks` [{header, lines: [{o, n, t, s | parts}]}] · `stats`.
