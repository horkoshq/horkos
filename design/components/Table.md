# Table

The dense data table: sticky header, 28 px rows, sortable columns with aria-sort, numbers right-aligned with tabular digits.

## When to use

Units, verdicts, usage, settings lists. Anything compared across rows.

## Anatomy and sizes

Header row on `bg-sunken` with 12 px semibold labels · body rows `row` height (28 px compact, 36 px comfortable) · first cell is the row header · dividers `border-subtle`.

## Variants

Default and compact (28 px rows, 8 px padding) for side panels.

## States

Row hover `bg-hover`; selected rows use `bg-selected` plus a check or bold label; sorted column shows an arrow and sets `aria-sort`.

## Keyboard

Sort buttons in the header are buttons. Row actions are real buttons or links inside cells.

## Accessibility

`th scope` on headers and row headers; a caption (visible or hidden) names the table.

## Content

Column labels are nouns, sentence case, units in the label (`Cost ($)`).

## Do

- Right-align numbers; left-align text and hashes.

## Don't

- Don't zebra-stripe; use dividers.
- Don't put more than one primary action in a row.

## What the consumer provides

`columns` [{key, label, sortable, numeric, render, sortValue}] · `rows` · `caption` · `initialSort`.
