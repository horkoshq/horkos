# Sidebar

The sidebar lists the stages of work with counts, then the room's views; the current item is marked with weight, border and aria-current.

## When to use

Primary navigation. Stages first (Needs you, Room, Queue, Units, Push turns, Runbooks), then views (Agents, Memory, Usage, Terminal, Settings).

## Anatomy and sizes

Brand row · section title (12 px tertiary) · items: 16 px icon, label, count. Rows are `row` height.

## Variants

Expanded (232 px) or rail (48 px, icons with counts as small badges, labels in aria-label and tooltip).

## States

Hover `bg-hover`. Current: `bg-surface`, a `border-control` outline, weight 650, accent icon. The needs-you count uses the ready outline when non-zero.

## Keyboard

Tab through links; the app adds `G` then a letter shortcuts (G N needs you, G Q queue) listed in the palette.

## Accessibility

`aria-current=page` on the current item. Counts are part of the link text in the rail.

## Content

Stage names are nouns and match view titles exactly.

## Do

- Show counts only when they are actionable.

## Don't

- Don't reorder stages per user; the order is the flow of work.

## What the consumer provides

`sections` [{title, items: [{id, label, icon, count, needsYou}]}] · `current` · `onSelect` · `collapsed` · `brand`.
