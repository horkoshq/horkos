# Inspector

The inspector is a right-hand panel of read-only facts about the selected item, grouped under small headings.

## When to use

Selected unit, turn, ask or message details at 1600 px and wider; overlays at narrower widths.

## Anatomy and sizes

Head (title, close) · groups: heading in 12 px semibold secondary, then a key/value list (`k-kv`).

## Variants

Docked (`inspector` width, 360 px) or overlay below `bp-laptop`.

## States

Empty: 'Select a unit, turn or message to see its details.'

## Keyboard

Escape closes an overlay inspector and returns focus to the selected row.

## Accessibility

A labelled complementary region.

## Content

Keys are nouns; values are facts, not sentences.

## Do

- Put copyable values (SHAs, refs) here.

## Don't

- Don't put actions that change state here; they belong to the panel that owns the item.

## What the consumer provides

`title` · `groups` [{title, rows: [[key, value]]}] · `onClose`.
