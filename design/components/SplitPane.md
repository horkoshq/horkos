# SplitPane

Two resizable panes with a separator you can drag or move with the keyboard.

## When to use

Log beside unit panel, code beside terminal.

## Anatomy and sizes

Pane · 9 px handle with a 1 px line and a 3 by 28 px grip · pane.

## Variants

Vertical split. Sizes persist per view in the app.

## States

Handle hover and focus use `border-strong`.

## Keyboard

Focus the handle: Left and Right move 16 px, Shift moves 64 px, Home and End go to the limits.

## Accessibility

`role=separator` with `aria-orientation`, `aria-valuenow`, min and max.

## Content

Give the separator a label naming the panes.

## Do

- Clamp to useful minimums (280 px).

## Don't

- Don't animate resizing.

## What the consumer provides

`start` · `end` · `initial` · `min` · `max` · `label`.
