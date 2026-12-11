# Card

A card groups a few facts about one item on a raised surface; interactive cards are buttons with a pressed state.

## When to use

Queue items, proposals, dashboard tiles. Not for page sections (use Panel).

## Anatomy and sizes

Raised surface, subtle border, `radius-6`, 12 px padding · head (title, meta) · body in secondary text · optional footer above a divider.

## Variants

Static or interactive; selected adds a 2 px `accent-border` and `bg-selected`.

## States

Hover strengthens the border; focus ring on interactive cards; selected as above.

## Keyboard

Interactive cards are buttons: Enter or Space toggles.

## Accessibility

Selection is border width plus fill plus `aria-pressed`, never fill alone.

## Content

Title first, the state pill as meta.

## Do

- Keep a card to one subject.

## Don't

- No coloured left-border accents.
- Don't nest cards.

## What the consumer provides

`title` · `meta` · `footer` · `selected` · `interactive` · children.
