# Panel

A panel is a titled region of a view with its own actions.

## When to use

Reviewers, fingerprints, settings sections.

## Anatomy and sizes

Head (title in `heading` style, actions right) above a divider · body with `panel-pad` (12 px compact, 16 px comfortable). Surface, subtle border, `radius-6`.

## Variants

Padded or flush body (tables).

## States

Static.

## Keyboard

Actions are buttons in the head.

## Accessibility

A labelled section; the title is a real heading at the right level.

## Content

Title is a noun.

## Do

- One subject per panel.

## Don't

- Don't nest panels more than once.

## What the consumer provides

`title` · `actions` · `pad` · `headingLevel` · children.
