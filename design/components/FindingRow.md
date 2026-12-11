# FindingRow

A finding row shows severity, the finding, where it is, who raised it and whether the operator waived it.

## When to use

Findings lists in the unit panel and review packs.

## Anatomy and sizes

Severity pill (urgent solid, high, medium, low) · title · location (code) · reviewer · status badge (Open or Waived by operator).

## Variants

Open, waived, fixed (struck out in history only).

## States

Static.

## Keyboard

The title links to the finding in context.

## Accessibility

Severity uses chevron icons (two up, one up, equals, down) and words, so red and amber are never the only cue.

## Content

Titles state the problem: 'Cursor is not stable across inserts'.

## Do

- Show urgent and high first.

## Don't

- Don't let anyone but the operator waive.

## What the consumer provides

`severity` · `title` · `where` · `by` · `slot` · `state`.
