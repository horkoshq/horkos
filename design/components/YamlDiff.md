# YamlDiff

The YAML diff shows every settings change as lines of horkos.yaml before saving, says whether it applies live, and blocks Save on errors.

## When to use

Every settings save (P4.13 gate: a save shows a diff first).

## Anatomy and sizes

Head ('Review changes to horkos.yaml', Applies live or Needs a restart) · diff lines: number, sign, text, comments kept · errors box (path and message) · footer: ledger note, Discard, Save changes.

## Variants

Applies live (go badge) or needs a restart (attention badge).

## States

Errors underline the line and disable Save.

## Keyboard

The diff is a focusable region; buttons in order.

## Accessibility

Signs plus hidden 'Added:' and 'Removed:' text; errors are an alert.

## Content

Errors name the YAML path: 'review.rules[2].paths must be a list of globs, got a string.'

## Do

- Keep the user's comments and key order in the preview.

## Don't

- Never show a secret in the diff.

## What the consumer provides

`file` · `lines` [{n, t, s, err}] · `errors` [{at, msg}] · `applies` · `onSave`.
